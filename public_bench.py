"""Bounded public-data studies for MicroStructAI 5.2. No external inference."""
import hashlib
import io
import json
import math
from pathlib import Path
import zipfile

import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion

import studies

ROOT = Path(__file__).resolve().parent / 'bench_data'
HASHES = json.loads((ROOT / 'manifest.json').read_bytes())
MODEL = 'sickle20230404'
CREDIT = 'Shrestha et al., erythroSight (2024), https://doi.org/10.20383/103.0916 · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · Derived proposals, overlays and AI assessments by MicroStructAI.'
GRADES = ['GOOD', 'MINOR_ERROR', 'MAJOR_ERROR', 'UNCERTAIN']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def asset(name):
    expected = HASHES[name]
    data = (ROOT / name).read_bytes()
    if sha(data) != expected:
        raise ValueError('Public reference checksum mismatch.')
    return data


def archive():
    return json.loads(asset('archive.json'))


def fetch(row):
    with zipfile.ZipFile(io.BytesIO(asset('crops.zip'))) as z:
        def read(field):
            raw = z.read(row['code'] + '_' + field + '.png')
            if sha(raw) != row[field]:
                raise ValueError('Case checksum mismatch.')
            return raw
        return read('source'), read('mask') if 'mask' in row else None


def decode(raw):
    if not raw or len(raw) > 1024**2 or not raw.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('Use one PNG up to 1 MiB.')
    if len(raw) < 33 or raw[24] != 8 or raw[25] not in (0, 2):
        raise ValueError('Use 8-bit grayscale without transparency.')
    try:
        with Image.open(io.BytesIO(raw), formats=['PNG']) as im:
            if im.mode not in ('L', 'RGB') or not all(20 <= d <= 256 for d in im.size) or im.n_frames != 1 or 'transparency' in im.info:
                raise ValueError('Use one 20–256 pixel grayscale crop per side without transparency.')
            x = np.array(im)
    except (OSError, Image.DecompressionBombError, SyntaxError) as err:
        raise ValueError('Cannot decode this PNG.') from err
    if x.ndim == 3:
        if np.any(x != x[:, :, :1]):
            raise ValueError('Colour channels differ. Supply grayscale DPC.')
        x = x[:, :, 0]
    return x


def load_net():
    import torch
    from cellpose import models
    # No pretrained path, fallback network fetch or model supplied by users.
    state = torch.load(io.BytesIO(asset(MODEL)), map_location='cpu', weights_only=True)
    net = models.CellposeModel(gpu=False, pretrained_model=False)
    net.net.load_state_dict(state, strict=True)
    net.diam_mean = net.net.diam_mean.detach().cpu().numpy()[0]
    net.diam_labels = net.net.diam_labels.detach().cpu().numpy()[0]
    return net


def png(x):
    buf = io.BytesIO()
    Image.fromarray(x).save(buf, format='PNG')
    return buf.getvalue()


def propose(net, x):
    if np.ptp(x) == 0:
        return None, 'constant image'
    seg = net.eval(x, channels=[0, 0], diameter=None, net_avg=False, normalize=True)[0]
    if seg.shape != x.shape:
        raise ValueError('Model output size mismatch.')
    if not seg.max():
        return None, 'no instance'
    idx = seg[x.shape[0] // 2, x.shape[1] // 2]
    if not idx:
        return None, 'centre outside proposals'
    mask = seg == idx
    if mask[[0, -1]].any() or mask[:, [0, -1]].any():
        return None, 'touches crop boundary'
    return png(mask.astype('uint8') * 255), 'requires human inspection'


def panel(x, out):
    src = np.repeat(x[:, :, None], 3, 2)
    mask = decode(out) > 0
    if mask.shape != x.shape:
        raise ValueError('Mask grid mismatch.')
    edge = src.copy()
    edge[mask & ~binary_erosion(mask)] = [255, 140, 0]
    return np.concatenate([src, np.repeat((255*mask.astype('uint8'))[:, :, None], 3, 2), edge], axis=1)


def bundle(code, raw, out, pic, ai, reviews, origin):
    meta = dict(version='5.2', model=MODEL, model_sha256=HASHES[MODEL], credit=CREDIT,
                engine='Cellpose 2.3.2 CPU', code=code, origin=origin, source_sha256=sha(raw),
                mask_sha256=sha(out), ai_review=ai, human_review_history=reviews,
                automatic_acceptance=False, scope='Proposal only. AI comments are visual triage. No automatic measurements or clinical inference.')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('provenance.json', json.dumps(meta, indent=2))
        z.writestr('proposal.png', out)
        z.writestr('panel.png', png(pic))
        z.writestr('source.png', png(decode(raw)))
    return buf.getvalue()


def motion():
    study = {}
    for key in ('sequence', 'first_tile'):
        score = studies.evaluate(asset(key + '.csv'), 'mechanism')
        score['scope'] = 'Curated flipping versus tank-treading only. Filename groups have no verified donor mapping. No general aggregation mechanism, stiffness or disease inference.'
        score['source'] = 'Darrin et al. Stage 2 demo, revision 470fa075405b1271919f1b4550797166b1d6fbe2. Derived descriptors only.'
        study[key] = score
    return study


def geometry():
    import cv2
    reference = json.loads(asset('rt_reference.json'))
    with np.load(io.BytesIO(asset('rt.npz')), allow_pickle=False) as data:
        xy = np.cumsum(data['delta'], axis=0, dtype=np.uint8).astype(np.int32)
        offsets, refs, hashes = data['offsets'], data['refs'], data['maskhash']
    n = reference['events']
    if n != 22000 or len(offsets) != n+1 or refs.shape != (n, 3) or hashes.shape != (n, 32):
        raise ValueError('Unexpected public geometry table.')
    result = np.empty_like(refs)
    matched = 0
    buf = np.zeros((96, 256), dtype=np.uint8)
    for i in range(n):
        c = xy[offsets[i]:offsets[i+1]]
        hull = cv2.convexHull(c)
        convex = cv2.contourArea(hull)
        result[i] = (cv2.contourArea(c), convex, 2*math.sqrt(math.pi*convex)/cv2.arcLength(hull, True))
        buf.fill(0)
        cv2.fillPoly(buf, [c], 1)
        matched += int(hashlib.sha256(buf).digest() == hashes[i].tobytes())
    errors = abs(result - refs)
    passed = matched == n and np.all(errors[:, :2] == 0) and np.all(errors[:, 2] <= 1e-6)
    return dict(events=n, mask_matches=matched, passed=bool(passed), doi=reference['doi'],
                source_sha256=reference['sha256'], derived_sha256=HASHES['rt.npz'],
                maximum_errors=dict(zip(['area_msd_px2','area_cvx_px2','circ'], errors.max(axis=0).tolist())),
                scope=reference['scope'], original_constant_images=reference['constant_images'])
