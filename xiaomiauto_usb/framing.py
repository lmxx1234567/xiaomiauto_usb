"""Experimental binary request framing for a pinned SSH control experiment.

The receiver has no listener of its own. Both endpoints opt in explicitly;
legacy JSON requests and responses remain unchanged. The binary header is
the same JSON metadata without the Base64 payload, followed by raw bytes.
"""
import errno
import json
import struct
import sys

from .manifest import LARGE_CHUNK, WIDE_BINARY_CHUNK, MAX_MANIFEST, unique_object

MAGIC = b"XUB1\n"
PREFIX = struct.Struct("!5sII")
MAX_HEADER = 2 * MAX_MANIFEST
VERSION = 1


def _validate(header, payload_size, max_chunk):
    if not isinstance(header,dict) or header.get("op") not in ("status","put","commit"):
        raise ValueError("invalid binary operation")
    fields = {"op","manifest","name","offset"} if header["op"]=="put" else {"op","manifest"}
    if set(header)!=fields or not isinstance(header["manifest"],str):
        raise ValueError("invalid binary header")
    if header["op"]=="put":
        if not 0 < payload_size <= max_chunk:
            raise ValueError("invalid binary payload")
    elif payload_size:
        raise ValueError("unexpected binary payload")


def encode_request(req, *, wide_binary=False):
    header = dict(req)
    data = header.pop("data",b"")
    if not isinstance(data,bytes):
        raise ValueError("binary payload must be bytes")
    _validate(header,len(data),WIDE_BINARY_CHUNK if wide_binary is True else LARGE_CHUNK)
    body = json.dumps(header,separators=(",",":")).encode()
    if not 0 < len(body) <= MAX_HEADER:
        raise ValueError("oversized binary header")
    return PREFIX.pack(MAGIC,len(body),len(data))+body+data


def _exact(inp, size, *, clean_eof=False):
    data = bytearray()
    while len(data)<size:
        block = inp.read(size-len(data))
        if not block:
            if clean_eof and not data:
                return None
            raise EOFError("truncated binary request")
        data.extend(block)
    return bytes(data)


def read_request(inp, max_chunk):
    prefix = _exact(inp,PREFIX.size,clean_eof=True)
    if prefix is None:
        return None
    magic,header_size,payload_size = PREFIX.unpack(prefix)
    # Reject impossible lengths before allocating or reading either body.
    if magic!=MAGIC or not 0 < header_size <= MAX_HEADER or not 0 <= payload_size <= max_chunk:
        raise ValueError("invalid binary prefix")
    header = json.loads(_exact(inp,header_size),object_pairs_hook=unique_object)
    _validate(header,payload_size,max_chunk)
    payload = _exact(inp,payload_size)
    return header,payload


def serve_binary(root, inp=None, out=None, *, large_chunks=False, wide_binary=False):
    """Separate explicit receiver entry; no autodetection or fallback."""
    from .receiver import Receiver
    inp = inp or sys.stdin.buffer
    out = out or sys.stdout.buffer
    receiver = Receiver(root,large_chunks=large_chunks,wide_binary=wide_binary)
    while True:
        try:
            frame = read_request(inp,receiver.max_chunk)
        except (ValueError,TypeError,EOFError,RecursionError):
            # Framing corruption cannot safely resynchronize the stream.
            return
        if frame is None:
            return
        header,payload = frame
        try:
            result = receiver.request(header,raw_data=payload if header["op"]=="put" else None)
        except OSError as exc:
            result = {"state":"full" if exc.errno in (errno.ENOSPC,errno.EDQUOT) else "error"}
        except (ValueError,KeyError,TypeError):
            result = {"state":"error"}
        out.write(json.dumps(result|{"binary_version":VERSION},separators=(",",":")).encode()+b"\n")
        out.flush()
