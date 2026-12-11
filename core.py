"""Pixel rules shared by preview preparation, export and regression tests."""
import numpy as np


CHANNELS = ('RGB', 'R', 'G', 'B', 'ALPHA')


def map_planes(planes, kind='COLOR', channel='RGB', depth_range=(0.0, 10.0)):
    shape = next(iter(planes.values())).shape
    out = np.ones((*shape, 4), dtype=np.float32)
    if kind == 'DEPTH':
        if len(planes) != 1:
            raise ValueError('Depth mapping requires a scalar pass')
        lo, hi = depth_range
        if hi <= lo:
            raise ValueError('Depth maximum must exceed minimum')
        v = next(iter(planes.values()))
        out[..., :3] = np.clip((v - lo) / (hi - lo), 0, 1)[..., None]
    elif kind == 'NORMAL':
        keys = ('X', 'Y', 'Z') if all(k in planes for k in 'XYZ') else ('R', 'G', 'B')
        if not all(k in planes for k in keys):
            raise ValueError('Normal mapping requires XYZ or RGB')
        out[..., :3] = np.stack([planes[k] for k in keys], -1) * .5 + .5
    else:
        if not all(k in planes for k in 'RGB'):
            raise ValueError('UNSUPPORTED: Choose Depth mapping for scalar or Normal for vector data')
        out[..., :3] = np.stack([planes[k] for k in 'RGB'], -1)
        if 'A' in planes:
            out[..., 3] = planes['A']
    if channel == 'ALPHA':
        if 'A' not in planes:
            raise ValueError('UNSUPPORTED: Source has no Alpha channel')
        out[..., :3] = planes['A'][..., None]
        out[..., 3] = 1
    elif channel != 'RGB':
        if channel not in planes:
            raise ValueError('MISSING: Color channel unavailable')
        out[..., :3] = planes[channel][..., None]
        out[..., 3] = 1
    invalid = ~np.isfinite(out).all(axis=-1)
    for plane in planes.values():
        invalid |= ~np.isfinite(plane)
    out[invalid] = (1, 0, 1, 1)
    return out


def compose(a, b, ratio=.5, horizontal=False, reverse=False, fit=False):
    """RGBA geometry only, bottom-up; keeps source values and alpha convention."""
    h, w = a.shape[:2]
    bh, bw = b.shape[:2]
    aligned = np.zeros_like(a)
    if fit:
        # Explicit nearest sampling, shared with the GPU texture sampler.
        xs = np.minimum(((np.arange(w) + .5) * bw / w).astype(int), bw - 1)
        ys = np.minimum(((np.arange(h) + .5) * bh / h).astype(int), bh - 1)
        aligned[:] = b[ys[:, None], xs]
    else:
        aligned[:min(h,bh), :min(w,bw)] = b[:min(h,bh), :min(w,bw)]
    if horizontal:
        choose_a = ((np.arange(h) + .5) / h >= 1 - ratio)[:, None]
    else:
        choose_a = ((np.arange(w) + .5) / w < ratio)[None, :]
    if reverse:
        choose_a = ~choose_a
    return np.where(choose_a[..., None], a, aligned)
