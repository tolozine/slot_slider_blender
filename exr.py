"""Small, strict reader for Blender's uncompressed scanline EXR snapshots.

Supports single/multipart, UINT/HALF/FLOAT. No third-party wheels; NumPy ships
with Blender. Compressed/tiled/deep/subsampled data is explicitly rejected.
"""
import io
import struct
import numpy as np


def _z(f):
    out = bytearray()
    while True:
        c = f.read(1)
        if not c:
            raise ValueError('Truncated EXR header')
        if c == b'\0':
            return out.decode('utf8')
        out.extend(c)
        if len(out) > 65536:
            raise ValueError('Invalid EXR string')


def _u(f, fmt):
    n = struct.calcsize(fmt)
    data = f.read(n)
    if len(data) != n:
        raise ValueError('Truncated EXR')
    return struct.unpack(fmt, data)


class Archive:
    def __init__(self, path):
        self.path = path
        self.parts = []
        with open(path, 'rb') as f:
            magic, version = _u(f, '<II')
            if magic != 20000630 or version & (0x200 | 0x800):
                raise ValueError('Only scanline, non-deep EXR is supported')
            self.multipart = bool(version & 0x1000)
            while True:
                attrs = {}
                while (name := _z(f)):
                    typ = _z(f)
                    size, = _u(f, '<I')
                    if size > 16 * 1024 * 1024:
                        raise ValueError('EXR header too large')
                    attrs[name] = (typ, f.read(size))
                if not attrs:
                    break
                if attrs['compression'][1] != b'\0':
                    raise ValueError('Snapshot must use uncompressed EXR')
                if attrs.get('type', ('', b'scanlineimage'))[1] != b'scanlineimage':
                    raise ValueError('Only scanline EXR is supported')
                xmin, ymin, xmax, ymax = struct.unpack('<4i', attrs['dataWindow'][1])
                w, h = xmax - xmin + 1, ymax - ymin + 1
                if w < 1 or h < 1 or w * h > 134217728:
                    raise ValueError('Image dimensions exceed the 128 megapixel limit')
                channels = []
                ch = io.BytesIO(attrs['channels'][1])
                while (name := _z(ch)):
                    kind, _, xs, ys = _u(ch, '<i4sii')
                    if kind not in (0, 1, 2) or (xs, ys) != (1, 1):
                        raise ValueError('Unsupported channel type or subsampling')
                    channels.append((name, kind))
                count = struct.unpack('<i', attrs['chunkCount'][1])[0] if self.multipart else h
                self.parts.append(dict(attrs=attrs, channels=channels,
                                       origin=(xmin, ymin), size=(w, h), count=count))
                if not self.multipart:
                    break
            for part in self.parts:
                part['offsets'] = _u(f, '<' + 'Q' * part['count'])
        self.groups = {}
        for idx, part in enumerate(self.parts):
            for name, kind in part['channels']:
                prefix, _, component = name.rpartition('.')
                key = prefix or 'Image.Color'
                self.groups.setdefault(key, {})[component or name] = (idx, name)
        if not self.groups:
            raise ValueError('EMPTY: No readable image channels')

    def read(self, key):
        if key not in self.groups:
            raise ValueError('MISSING: Pass no longer available')
        group = self.groups[key]
        parts = {idx for idx, _ in group.values()}
        if len(parts) != 1:
            raise ValueError('UNSUPPORTED: Channels span multiple EXR parts')
        pi = next(iter(parts))
        part = self.parts[pi]
        w, h = part['size']
        planes = {c: np.empty((h, w), dtype=np.float32) for c in group}
        by_name = {name: c for c, (_, name) in group.items()}
        seen = set()
        dtypes = {0: '<u4', 1: '<f2', 2: '<f4'}
        with open(self.path, 'rb') as f:
            for offset in part['offsets']:
                f.seek(offset)
                if self.multipart and _u(f, '<i')[0] != pi:
                    raise ValueError('Invalid EXR part offset')
                y, length = _u(f, '<ii')
                y -= part['origin'][1]
                if not 0 <= y < h or y in seen:
                    raise ValueError('Invalid EXR scanline')
                seen.add(y)
                data = f.read(length)
                pos = 0
                for name, kind in part['channels']:
                    dt = np.dtype(dtypes[kind]); n = w * dt.itemsize
                    if pos + n > len(data):
                        raise ValueError('Truncated EXR scanline')
                    if name in by_name:
                        # EXR origin is top-left; Blender Image buffers are bottom-up.
                        planes[by_name[name]][h - 1 - y] = np.frombuffer(data, dt, w, pos)
                    pos += n
                if pos != length:
                    raise ValueError('Unexpected scanline size')
        if len(seen) != h:
            raise ValueError('Incomplete EXR image')
        return planes, part['origin']
