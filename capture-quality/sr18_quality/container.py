"""Sequential reader for ROS 2 MCAP files. Indexes are never used for ordering."""

import io
import struct
import zlib
from collections import Counter
from .common import FormatError, window

MAGIC = b"\x89MCAP0\r\n"
MAX = 64 << 20
U32 = struct.Struct("<I").unpack_from


def require(condition, text="mcap.structure"):
    if not condition:
        raise FormatError(text)


class Cursor:
    def __init__(self, data):
        self.buf, self.p = memoryview(data), 0

    def take(self, size):
        end = self.p + size
        require(size >= 0 and end <= len(self.buf), "mcap.length")
        s = self.buf[self.p : end]
        self.p = end
        return s

    def word(self, fmt):
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))

    def string(self):
        (n,) = self.word("<I")
        require(n <= 16384, "mcap.length")
        return bytes(self.take(n)).decode("utf8")

    def rest(self):
        return self.buf[self.p :]


def records(stream):
    while True:
        start = stream.read(9)
        if not start:
            break
        require(len(start) == 9, "mcap.truncated")
        code, n = struct.unpack("<BQ", start)
        require(code > 0 and n <= MAX, "mcap.length")
        b = stream.read(n)
        require(len(b) == n, "mcap.truncated")
        yield code, start, b
        if code == 2:
            break


def expand(method, buf, length):
    require(length <= MAX, "mcap.length")
    if not method:
        data = buf
    elif method == "zstd":
        try:
            import zstandard as zs
        except ImportError:
            raise FormatError("mcap.codec") from None
        try:
            param = zs.get_frame_parameters(buf)
            require(
                param.content_size in (length, zs.CONTENTSIZE_UNKNOWN) and param.window_size <= MAX,
                "mcap.length",
            )
            data = zs.ZstdDecompressor().decompress(
                buf, max_output_size=max(1, length), allow_extra_data=False
            )
        except (zs.ZstdError, TypeError):
            raise FormatError("mcap.compression") from None
    elif method == "lz4":
        try:
            import lz4.frame
        except ImportError:
            raise FormatError("mcap.codec") from None
        try:
            dec = lz4.frame.LZ4FrameDecompressor()
            data = dec.decompress(buf, max_length=length + 1)
            require(dec.eof and not dec.unused_data, "mcap.compression")
        except RuntimeError:
            raise FormatError("mcap.compression") from None
    else:
        raise FormatError("mcap.codec")
    require(len(data) == length, "mcap.length")
    return data


class BagReader:
    def __init__(self, r, listener):
        self.r, self.listener = r, listener
        self.schemas, self.channels = {}, {}
        self.methods = Counter()
        self.direct = 0
        self.count = self.chunks = self.checked = self.attachment = self.checked_att = 0
        self.first = self.last = None
        self.low = self.high = self.stats = self.data_crc = self.summary_crc = None

    def check(self, stored, value, code):
        if stored:
            require(stored == value, "mcap.crc_" + code)
            return True
        return None

    def consume(self, code, b, offset, summary=False):
        cur = Cursor(b)
        if code == 3:
            (sid,) = cur.word("<H")
            name, encoding = cur.string(), cur.string()
            cur.take(cur.word("<I")[0])
            require(sid and sid <= 65535 and len(self.schemas) < 4096)
            info = (name, encoding, zlib.crc32(b))
            require(self.schemas.get(sid, info) == info)
            if not summary:
                self.schemas[sid] = info
        elif code == 4:
            cid, sid = cur.word("<HH")
            topic, encoding = cur.string(), cur.string()
            cur.take(cur.word("<I")[0])
            require((not sid or sid in self.schemas or summary) and len(self.channels) < 4096)
            info = (sid, topic, encoding, zlib.crc32(b))
            require(self.channels.get(cid, info) == info)
            if not summary:
                self.channels[cid] = info
        elif code == 5:
            cid, seq, log, pub = cur.word("<HIQQ")
            require(cid in self.channels and not summary)
            sid, topic, encoding, _ = self.channels[cid]
            schema = self.schemas[sid][0] if sid else ""
            if self.count == 0:
                self.first = self.low = self.high = log
            self.count += 1
            self.low = min(log, self.low)
            self.high = max(log, self.high)
            self.last = log
            self.listener.message(topic, schema, encoding, cid, seq, log, pub, cur.rest(), offset)

    def run(self, stream):
        offset = 8
        require(stream.read(8) == MAGIC, "mcap.magic")
        crc = zlib.crc32(MAGIC)
        after = summary_offsets = None
        footer = False
        for code, hdr, b in records(stream):
            end = offset + 9 + len(b)
            require((offset == 8) == (code == 1))
            cur = Cursor(b)
            if code == 1:
                require(cur.string() in ("ros2", ""), "mcap.profile")
                cur.string()
            if code == 2:
                require(after and len(b) == 20)
                start, refs, value = cur.word("<QQI")
                require(start == (after if offset != after else 0))
                require(refs == (summary_offsets or 0))
                self.summary_crc = self.check(value, zlib.crc32(hdr + b[:16], crc), "summary")
                footer = True
                break
            if code == 15:
                require(after is None and len(b) == 4)
                self.data_crc = self.check(cur.word("<I")[0], crc, "data")
                after = end
                crc = 0
            else:
                crc = zlib.crc32(b, zlib.crc32(hdr, crc))
                if after:
                    require(code not in (1, 5, 6, 7, 9, 12))
                    if code == 14:
                        summary_offsets = summary_offsets or offset
                        _, where, length = cur.word("<BQQ")
                        require(
                            after <= where <= summary_offsets and where + length <= summary_offsets
                        )
                    if code == 11:
                        require(self.stats is None)
                        self.stats = cur.word("<Q")[0]
                else:
                    require(code not in (8, 10, 11, 13, 14))
            if code == 5:
                self.direct += 1
            if code in (3, 4, 5):
                self.consume(code, b, offset, bool(after))
            elif code == 6:
                _, _, length, expected = cur.word("<QQQI")
                method = cur.string()
                raw = expand(method, cur.take(cur.word("<Q")[0]), length)
                self.methods[method or "none"] += 1
                self.chunks += 1
                if self.check(expected, zlib.crc32(raw), "chunk"):
                    self.checked += 1
                for op, _, block in records(io.BytesIO(raw)):
                    require(op in (3, 4, 5) or op >= 128)
                    self.consume(op, block, offset)
            elif code == 9:
                cur.take(16)
                cur.string()
                cur.string()
                cur.take(cur.word("<Q")[0])
                actual = zlib.crc32(cur.buf[: cur.p])
                self.attachment += 1
                if self.check(cur.word("<I")[0], actual, "attachment"):
                    self.checked_att += 1
            offset = end
        require(footer and stream.read(8) == MAGIC and not stream.read(1), "mcap.truncated")
        require(self.stats is None or self.stats == self.count, "mcap.statistics")
        require(self.listener.selected, "mcap.topics")
        if not self.data_crc and (not self.chunks or self.chunks != self.checked or self.direct):
            self.r.flag("mcap.coverage", "limited")

    def save(self):
        self.r.put(
            "container",
            window(
                "mcap.file_order",
                "log_ns",
                self.first,
                self.last,
                messages=self.count,
                unchunked_messages=self.direct,
                min_log=self.low,
                max_log=self.high,
                chunks=self.chunks,
                compression=dict(self.methods),
                chunks_crc_checked=self.checked,
                attachments=self.attachment,
                attachment_crc_checked=self.checked_att,
                data_crc_verified=self.data_crc,
                summary_crc_verified=self.summary_crc,
            ),
        )
