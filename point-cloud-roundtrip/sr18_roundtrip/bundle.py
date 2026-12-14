"""MCAP message-level round trips. Point bytes must come from PCD or CSV."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter

from mcap.records import (
    Attachment,
    Channel,
    DataEnd,
    Footer,
    Header,
    Message,
    Metadata,
    Schema,
)
from mcap.stream_reader import StreamReader
from mcap.writer import Writer, CompressionType

from . import __version__
from . import cdr
from .points import (
    MAX_BYTES,
    jline,
    nan_bits,
    need,
    read_csv,
    read_pcd,
    safe_size,
    sha,
    write_csv,
    write_pcd,
    load_file,
)
from .profile import summarize, to_ros, CAPS, ROS

MAGIC = "sr18-roundtrip/1"
LINE_LIMIT = 16 * 1024 * 1024
BAG_LIMIT = 1 << 43
LIBRARY = f"sr18-roundtrip/{__version__}"


class MissingFields(ValueError):
    pass


def require(report, requested):
    required = set(requested.split(",")) if requested else set()
    need(
        not required - CAPS,
        "Unknown requirement: " + ", ".join(sorted(required - CAPS)),
    )
    missing = required - set(report["capabilities"])
    if missing:
        raise MissingFields(
            "Cannot guarantee "
            + ", ".join(sorted(missing))
            + ". "
            + " | ".join(report["warnings"][:10])
        )


def cloud(schema):
    return schema is not None and schema.name in (cdr.MSG, "sensor_msgs/PointCloud2")


def records(path):
    """Stream through the physical file, including data CRCs and the footer."""
    safe_size(path, BAG_LIMIT)
    data_done = footer = False
    schemas = {}
    channels = {}
    with path.open("rb") as f:
        for obj in StreamReader(
            f, validate_crcs=True, record_size_limit=MAX_BYTES + LINE_LIMIT
        ).records:
            if isinstance(obj, Header):
                need(obj.profile == "ros2", "Expected the ros2 MCAP profile")
                yield "header", obj
            elif isinstance(obj, DataEnd):
                data_done = True
            elif isinstance(obj, Footer):
                footer = True
            elif isinstance(obj, Attachment):
                raise ValueError(
                    "MCAP attachments require a separate archive. No bundle created."
                )
            elif isinstance(obj, Schema):
                if obj.id in schemas:
                    need(obj == schemas[obj.id], "Schema changed for an existing ID")
                else:
                    need(not data_done and obj.id > 0, "Unexpected MCAP schema ID")
                    schemas[obj.id] = obj
                    yield "schema", obj
            elif isinstance(obj, Channel):
                if obj.id in channels:
                    need(obj == channels[obj.id], "Channel changed for an existing ID")
                else:
                    need(
                        not data_done
                        and (obj.schema_id == 0 or obj.schema_id in schemas),
                        "Channel has no schema",
                    )
                    channels[obj.id] = obj
                    yield "channel", obj
            elif isinstance(obj, Metadata):
                yield "metadata", obj
            elif isinstance(obj, Message):
                need(
                    not data_done and obj.channel_id in channels,
                    "Message has no matching channel",
                )
                ch = channels[obj.channel_id]
                kind = cloud(schemas.get(ch.schema_id))
                if kind:
                    need(
                        ch.message_encoding == "cdr",
                        "Expected CDR PointCloud2 messages",
                    )
                yield "frame" if kind else "other", (obj, ch)
        need(data_done and footer and not f.read(1), "Truncated MCAP or trailing bytes")


def encode_info(tag, obj):
    if tag == "header":
        return {"type": tag, "profile": obj.profile, "library": obj.library}
    if tag == "schema":
        return {
            "type": tag,
            "id": obj.id,
            "name": obj.name,
            "encoding": obj.encoding,
            "data": cdr.b64(obj.data),
        }
    if tag == "channel":
        return {
            "type": tag,
            "id": obj.id,
            "schema": obj.schema_id,
            "topic": obj.topic,
            "encoding": obj.message_encoding,
            "metadata": obj.metadata,
        }
    if tag == "metadata":
        return {"type": tag, "name": obj.name, "metadata": obj.metadata}
    raise ValueError("Unknown MCAP record")


def msg_info(tag, msg):
    return dict(
        type=tag,
        channel=msg.channel_id,
        sequence=msg.sequence,
        log_ns=msg.log_time,
        publish_ns=msg.publish_time,
        sha256=hashlib.sha256(msg.data).hexdigest(),
    )


def signature(path):
    """Hash the logical stream. Different container bytes and numeric IDs are fine."""
    events = hashlib.sha256()
    channels = {}
    schemas = {0: None}
    metadata = []
    counts = Counter()

    def digest(obj):
        return hashlib.sha256(
            json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    for kind, obj in records(path):
        if kind in ("schema", "channel"):
            info = encode_info(kind, obj)
            current = info.pop("id")
            if kind == "channel":
                info["schema"] = schemas[info["schema"]]
                channels[current] = digest(info)
            else:
                schemas[current] = digest(info)
        elif kind == "metadata":
            metadata.append(digest(encode_info(kind, obj)))
        elif kind in ("frame", "other"):
            msg, ch = obj
            info = msg_info(kind, msg)
            info["channel"] = channels[msg.channel_id]
            counts[ch.topic] += 1
            events.update(jline(info).encode("ascii"))
    return {
        "stream_sha256": events.hexdigest(),
        "topics": dict(counts),
        "channel_hashes": sorted(channels.values()),
        "schema_hashes": sorted(x for x in schemas.values() if x),
        "metadata_hashes": sorted(metadata),
    }


def compare(a, b):
    before, after = signature(a), signature(b)
    need(
        before["topics"] and before == after,
        "Different ordered messages, clocks, channels, schemas or metadata",
    )
    return {
        "match": True,
        "level": "ordered messages and metadata",
        "topics": before["topics"],
        "stream_sha256": before["stream_sha256"],
    }


class Overview:
    def __init__(self, profile):
        self.profile = profile
        self.caps = CAPS.copy()
        self.notes = Counter()
        self.topics = Counter()
        self.counts = Counter()
        self.layouts = {}
        self.prev = {}
        self.window = {}

    def frame(self, topic, env, table, msg):
        result = summarize(table, self.profile, env.stamp, env.frame_id)
        self.caps.intersection_update(result["capabilities"])
        self.notes.update(result["warnings"])
        self.counts.update(
            frames=1,
            points=len(table.data),
            nonfinite_xyz=result["nonfinite_xyz"],
            origin_points=result["origin_points"],
            nonzero_offsets=result.get("nonzero_offsets", 0),
            log_differs_from_stamp=int(msg.log_time != env.stamp),
            publish_differs_from_log=int(msg.log_time != msg.publish_time),
        )
        if env.dense and result["nonfinite_xyz"]:
            self.notes["is_dense is true with non-finite XYZ"] += 1
            self.caps.discard("deskew-inputs")
        layout = {"topic": topic, **env.layout()}
        layout_key = jline(layout)
        if layout_key not in self.layouts:
            need(len(self.layouts) < 512, "Too many distinct message layouts")
            self.layouts[layout_key] = {"layout": layout, "frames": 0, "points": 0}
        row = self.layouts[layout_key]
        row["frames"] += 1
        row["points"] += len(table.data)
        clocks = {
            "stamp_ns": env.stamp,
            "log_ns": msg.log_time,
            "publish_ns": msg.publish_time,
        }
        if topic in self.prev:
            prev, frame = self.prev[topic]
            if env.frame_id != frame:
                self.notes["frame_id changes within a topic"] += 1
                self.caps.difference_update({"deskew-inputs", "frame"})
            for key, t in clocks.items():
                if t <= prev[key]:
                    self.notes[f"Non-increasing {key} on {topic}"] += 1
                    self.caps.discard("deskew-inputs")
        self.prev[topic] = (clocks, env.frame_id)
        self.window.setdefault(topic, {"first": clocks})["last"] = clocks
        return result

    def finish(self):
        need(self.counts["frames"] > 0, "No PointCloud2 messages found")
        return dict(
            profile=self.profile,
            **self.counts,
            topics=dict(self.topics),
            clocks=self.window,
            layouts=list(self.layouts.values()),
            capabilities=sorted(self.caps),
            warnings=sorted(self.notes),
            warning_counts=dict(self.notes),
        )


class Sink:
    def __init__(self, root, fmt):
        self.root = root
        self.formats = ("pcd", "csv") if fmt == "both" else (fmt,)
        need(set(self.formats) <= {"pcd", "csv"}, "Unknown format")
        for key in self.formats:
            (root / key).mkdir()
        self.index = 0
        self.messages = 0

    def add(self, row):
        text = jline(row)
        need(len(text) <= LINE_LIMIT, "Manifest record too large")
        self.log.write(text)

    def emit(self, tag, msg, raw, env=None, table=None, details=None):
        row = msg_info(tag, msg)
        self.messages += 1
        row["size"] = len(raw)
        self.side.write(raw)
        if tag == "frame":
            self.index += 1
            row.update(
                index=self.index,
                prefix=cdr.b64(env.prefix),
                suffix=cdr.b64(env.suffix),
                table=table.schema(),
                point_sha256=table.signature(),
                clocks=details["time_source"],
                frame_id=env.frame_id,
                stamp_ns=env.stamp,
                source_layout=env.layout(),
                row_step=env.stride,
                is_dense=env.dense,
            )
            for fmt in self.formats:
                file = self.root / fmt / f"{self.index:06d}.{fmt}"
                if fmt == "pcd":
                    write_pcd(file, table)
                else:
                    row["nan_bits"] = nan_bits(table)
                    write_csv(file, table)
                row[fmt + "_sha256"] = sha(file)
        self.add(row)


def walk(path, profile, sink=None):
    summary = Overview(profile)
    for tag, obj in records(path):
        if tag not in ("frame", "other"):
            if sink:
                sink.add(encode_info(tag, obj))
            continue
        msg, ch = obj
        summary.topics[ch.topic] += 1
        if tag == "frame":
            env = cdr.parse(msg.data)
            table, gaps = env.extract(msg.data)
            d = summary.frame(ch.topic, env, table, msg)
            if sink:
                sink.emit(tag, msg, gaps, env, table, d)
        elif sink:
            sink.emit(tag, msg, msg.data)
    return summary.finish()


def inspect(path, profile):
    if path.suffix.lower() == ".mcap":
        return walk(path, profile)
    table = load_file(path)
    report = summarize(table, profile)
    report.update(table.schema())
    return report


def export(path, root, fmt="both", profile="unknown", required=""):
    sink = Sink(root, fmt)
    manifest = root / "manifest.jsonl"
    data = root / "other.bin"
    with (
        manifest.open("x", encoding="ascii", newline="\n") as sink.log,
        data.open("xb") as sink.side,
    ):
        report = walk(path, profile, sink)
    require(report, required)
    report.update(
        format=MAGIC,
        version=__version__,
        formats=list(sink.formats),
        messages=sink.messages,
        manifest_sha256=sha(manifest),
        side_sha256=sha(data),
    )
    with (root / "report.json").open("x", encoding="ascii") as f:
        f.write(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return report


def writer(f):
    w = Writer(
        f, compression=CompressionType.NONE, enable_crcs=True, enable_data_crcs=True
    )
    w.start(profile="ros2", library=LIBRARY)
    return w


def rebuild_frame(root, via, i, r, padding):
    need(type(r["index"]) is int and i == r["index"], "Unexpected frame number")
    path = root / via / f"{i:06d}.{via}"
    safe_size(path, MAX_BYTES * 6)
    need(
        sha(path) == r[via + "_sha256"], f"Edited or damaged {via.upper()} at frame {i}"
    )
    if via == "pcd":
        table = read_pcd(path)
    else:
        table = read_csv(path, r["table"], r["nan_bits"])
    need(table.signature() == r["point_sha256"], f"Point values changed at frame {i}")
    env = cdr.parse(cdr.un64(r["prefix"]), cdr.un64(r["suffix"]))
    need(
        env.stamp == r["stamp_ns"]
        and env.frame_id == r["frame_id"]
        and env.layout() == r["source_layout"]
        and env.stride == r["row_step"]
        and env.dense == r["is_dense"],
        "Mismatch in frame metadata",
    )
    return env.rebuild(table, padding)


def restore(root, via, dest):
    report = root / "report.json"
    safe_size(report, LINE_LIMIT)
    desc = json.loads(report.read_text(encoding="ascii"))
    need(
        desc["format"] == MAGIC and via in ("pcd", "csv") and via in desc["formats"],
        "Format missing from this bundle",
    )
    need(
        not root.is_symlink() and not (root / via).is_symlink(),
        "Symlinked bundle paths are unsupported",
    )
    m, side = root / "manifest.jsonl", root / "other.bin"
    for file, key in ((m, "manifest_sha256"), (side, "side_sha256")):
        safe_size(file, BAG_LIMIT)
        need(sha(file) == desc[key], f"Edited or damaged {file.name}")
    schemas = {0: 0}
    channels = {}
    frames = messages = 0
    with (
        dest.open("xb") as f,
        m.open("r", encoding="ascii") as rows,
        side.open("rb") as blobs,
    ):
        w = writer(f)
        header = False
        for line in iter(lambda: rows.readline(LINE_LIMIT + 1), ""):
            need(len(line) <= LINE_LIMIT, "Oversized manifest record")
            r = json.loads(line)
            kind = r["type"]
            if kind == "header":
                need(not header and r["profile"] == "ros2", "Unexpected MCAP header")
                header = True
            elif kind == "schema":
                need(r["id"] not in schemas, "Duplicate schema")
                schemas[r["id"]] = w.register_schema(
                    r["name"], r["encoding"], cdr.un64(r["data"])
                )
            elif kind == "channel":
                need(r["id"] not in channels, "Duplicate channel")
                channels[r["id"]] = w.register_channel(
                    r["topic"], r["encoding"], schemas[r["schema"]], r["metadata"]
                )
            elif kind == "metadata":
                w.add_metadata(r["name"], r["metadata"])
            elif kind in ("frame", "other"):
                messages += 1
                need(
                    type(r["size"]) is int and 0 <= r["size"] <= MAX_BYTES,
                    "Invalid side record size",
                )
                raw = blobs.read(r["size"])
                need(len(raw) == r["size"], "Truncated side file")
                if kind == "frame":
                    frames += 1
                    raw = rebuild_frame(root, via, frames, r, raw)
                need(
                    hashlib.sha256(raw).hexdigest() == r["sha256"],
                    f"Message {messages} changed",
                )
                w.add_message(
                    channel_id=channels[r["channel"]],
                    log_time=r["log_ns"],
                    publish_time=r["publish_ns"],
                    sequence=r["sequence"],
                    data=raw,
                )
            else:
                raise ValueError("Unsupported manifest record")
        need(
            header
            and not blobs.read(1)
            and frames == desc["frames"] > 0
            and messages == desc["messages"],
            "Incomplete bundle or unexpected trailing bytes",
        )
        w.finish()
    return {
        "via": via,
        "messages": messages,
        "frames": frames,
        "points": desc["points"],
        "message_bytes_verified": True,
    }


def pack(
    paths,
    dest,
    profile,
    frame_id,
    topic,
    stamp=None,
    drop_origin=False,
    required="",
    *,
    decoded=False,
    skipped=0,
):
    """Create a point-only bag from a declared source. No simulated IMU or TF."""
    need(
        paths and (len(paths) == 1 or stamp is None),
        "Use --stamp-ns with a single input",
    )
    need(
        re.fullmatch(r"/[A-Za-z_]\w*(?:/[A-Za-z_]\w*)*", topic, re.ASCII),
        "Invalid absolute ROS topic",
    )
    need(
        re.fullmatch(r"[A-Za-z_][A-Za-z_0-9/-]*", frame_id),
        "Expected a ROS frame name without a leading slash",
    )
    actions = set()
    removed = 0
    if decoded:
        actions.add(
            f"External decoder. Omitted {skipped} edge frames. Device seconds and nanoseconds are the source clock."
        )
    prev = None
    summary = Overview(ROS)
    with dest.open("xb") as f:
        w = writer(f)
        schema = w.register_schema(cdr.MSG, "ros2msg", cdr.SCHEMA)
        cid = w.register_channel(topic, "cdr", schema)
        for i, path in enumerate(paths):
            source = load_file(path)
            if decoded:
                need(
                    {
                        "x",
                        "y",
                        "z",
                        "intensity",
                        "timestamp",
                        "timestamp_s",
                        "timestamp_ns",
                        "channel",
                        "echo",
                        "contamination",
                        "azimuth_raw",
                        "distance_cm",
                    }
                    <= set(source.data.dtype.names),
                    "Expected extended SR18 PCD from the external decoder",
                )
            table, when, notes = to_ros(source, profile, stamp, drop_origin)
            removed += len(source.data) - len(table.data)
            actions.update(note for note in notes if not note.startswith("Removed "))
            need(
                prev is None or when > prev,
                "Frame times must increase in the supplied order",
            )
            msg = cdr.encode(table, when, frame_id)
            env = cdr.parse(msg)
            header = Message(
                channel_id=cid, sequence=i, log_time=when, publish_time=when, data=msg
            )
            summary.topics[topic] += 1
            summary.frame(topic, env, table, header)
            w.add_message(
                channel_id=cid, log_time=when, publish_time=when, sequence=i, data=msg
            )
            prev = when
        result = summary.finish()
        result["removed_origins"] = removed
        if removed:
            actions.add(
                f"Removed {removed} zero-XYZ points in total and flattened affected tables"
            )
        require(result, required)
        actions.add(
            "Point-only bag. Log and publish times copied from the header. No IMU or TF synthesized."
        )
        result["changes"] = sorted(actions)
        w.add_metadata(
            "sr18-roundtrip",
            {"profile": profile, "changes": jline(result["changes"]).strip()},
        )
        w.finish()
    return result
