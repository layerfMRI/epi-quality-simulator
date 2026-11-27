#!/usr/bin/env python3
"""Build the embedded anatomy for epi-quality-simulator.html from NIfTI maps.

Usage:
  python3 tools/build_phantom.py DIR [--slice K] [--html epi-quality-simulator.html]

DIR must contain c1_GM.nii, c2_WM.nii, c3_CSF.nii, c4_Fat.nii, c5_everytign_else.nii,
activation.nii (t map) and warp_field_offresonance.nii, all on the same grid.

Output (gzip, base64) is written into <script data-epq="phantom"> of the HTML snippet, and
index.html next to it is regenerated. Layout:
  7 classes (gm, wm, csf, fat, soft, ven, art) x 7 sub-slices x 256x256 uint8, fraction*31
  activation weight, 7 x 256x256 uint8, w*250/1.5
  field map at slice centre, 128x128 int16 LE, unit*200 (brain mean removed)
  through-plane field gradient, 128x128 int16 LE, unit/mm*2000
Truth grid: FOV 200 mm, 256x256, x = patient left, y = anterior, row 0 = anterior.
"""
import argparse, base64, gzip, os, re
import nibabel as nib
import numpy as np
from scipy import ndimage as ndi

ap = argparse.ArgumentParser()
ap.add_argument('dir')
ap.add_argument('--slice', type=int, default=None, help='centre slice index (default: middle)')
ap.add_argument('--html', default=os.path.join(os.path.dirname(__file__), '..', 'epi-quality-simulator.html'))
a = ap.parse_args()

FILES = {'gm': 'c1_GM.nii', 'wm': 'c2_WM.nii', 'csf': 'c3_CSF.nii', 'fat': 'c4_Fat.nii',
         'soft': 'c5_everytign_else.nii', 'act': 'activation.nii', 'b0': 'warp_field_offresonance.nii'}
img = nib.load(os.path.join(a.dir, FILES['gm']))
aff, inv = img.affine, np.linalg.inv(img.affine)
assert nib.aff2axcodes(aff)[:2] in (('L', 'A'), ('R', 'A')), 'expects axial in-plane axes'
D = {k: np.asarray(nib.load(os.path.join(a.dir, f)).get_fdata(), dtype=np.float32) for k, f in FILES.items()}
nx, ny, nz = D['gm'].shape
KC = a.slice if a.slice is not None else nz // 2
dz = abs(aff[2, 2])
KS = [min(max(KC + o, 0), nz - 1) for o in range(-3, 4)]

# centre the brain (GM+WM+CSF) of the centre slice in the 200 mm FOV
brain3 = D['gm'] + D['wm'] + D['csf']
ii, jj = np.nonzero(brain3[:, :, KC] > 0.5)
cw = aff @ [(ii.min() + ii.max()) / 2, (jj.min() + jj.max()) / 2, KC, 1]
NT = 256
g = (np.arange(NT) + 0.5) * 200 / NT - 100
X, Y = np.meshgrid(g, -g)                       # X: patient left (+), Y: anterior (+)
wx, wy = cw[0] - X, cw[1] + Y                   # RAS world
vi = inv[0, 0] * wx + inv[0, 1] * wy + inv[0, 3]
vj = inv[1, 0] * wx + inv[1, 1] * wy + inv[1, 3]
# where the acquired FOV clips the head laterally, mirror about the midline
bad = (vi < 0.5) | (vi > nx - 1.5)
wxm = cw[0] + X
vim = inv[0, 0] * wxm + inv[0, 1] * wy + inv[0, 3]
VI = np.where(bad, vim, vi)
def rs(vol, k): return ndi.map_coordinates(vol[:, :, k], [VI, vj], order=1, mode='constant', cval=0)

T = ['gm', 'wm', 'csf', 'fat', 'soft']
F = {k: np.clip(np.stack([rs(D[k], s) for s in KS]), 0, 1) for k in T}
tot = sum(F[k] for k in T)
for k in T: F[k] = F[k] / np.maximum(tot, 1)
head = ndi.binary_fill_holes(ndi.binary_opening(sum(F[k][3] for k in T) > 0.3, iterations=2))
head = ndi.binary_dilation(head, iterations=3)
for k in T: F[k] = np.where(head[None] & (F[k] > 0.02), F[k], 0)

# vessels (x, y, radius in mm), placed in sulcal / sinus CSF of the centre slice
VEN = [(4, -71, 3.0), (2, 65, 2.2), (-30.9, -57.4, 1.0), (37.9, -53.5, 1.0), (-53.5, -21.5, 0.9), (53.5, -23.0, 0.9)]
ART = [(1.2, 26.2, 1.0), (0.4, 9.0, 0.9), (-2.0, 45.7, 0.9), (-59.8, 15.2, 1.0), (60.5, 9.0, 1.0)]
ss = 4
gs = (np.arange(NT * ss) + 0.5) * 200 / (NT * ss) - 100
XS, YS = np.meshgrid(gs, -gs)
def disc(L):
    m = np.zeros(XS.shape)
    for x, y, r in L: m[np.hypot(XS - x, YS - y) < r] = 1
    return m.reshape(NT, ss, NT, ss).mean((1, 3))
ven, art = disc(VEN), disc(ART)
vs = np.clip(ven + art, 0, 1)
for k in T: F[k] *= (1 - vs)
F['ven'] = np.broadcast_to(ven, F['gm'].shape)
F['art'] = np.broadcast_to(art, F['gm'].shape)

# activation weight from the t map: light smoothing, linear above t=4, 1 at t=15, cap 1.5
t = D['act'].copy()
for k in range(nz): t[:, :, k] = ndi.gaussian_filter(t[:, :, k], 0.6)
tt = np.stack([rs(t, s) for s in KS])
bb = np.stack([rs(brain3, s) for s in KS])
act = np.clip((tt - 4) / 11, 0, 1.5) * np.clip(bb, 0, 1) * (1 - vs)

# off-resonance (field-map units) at the centre slice and its through-plane gradient
b0 = np.stack([rs(D['b0'], s) for s in (max(KC - 1, 0), KC, min(KC + 1, nz - 1))])
brain = (F['gm'][3] + F['wm'][3]) > 0.5
cen = b0[1] - b0[1][brain].mean()
gz = (b0[2] - b0[0]) / (2 * dz)
hd = ndi.binary_dilation(head, iterations=6)
def half(x): return np.where(hd, x, 0).reshape(128, 2, 128, 2).mean((1, 3))

parts = [np.round(F[k] * 31).astype(np.uint8) for k in T + ['ven', 'art']]
parts.append(np.round(act / 1.5 * 250).astype(np.uint8))
parts.append(np.round(np.clip(half(cen) / 0.005, -32767, 32767)).astype('<i2'))
parts.append(np.round(np.clip(half(gz) / 0.0005, -32767, 32767)).astype('<i2'))
blob = b''.join(p.tobytes() for p in parts)
b64 = base64.b64encode(gzip.compress(blob, 9, mtime=0)).decode()
print('slice %d (+-3), raw %d B, embedded %d B; field range in brain %.2f..%.2f' % (KC, len(blob), len(b64), cen[brain].min(), cen[brain].max()))

html = open(a.html).read()
new, n = re.subn(r'(<script type="text/plain" data-epq="phantom">)[^<]*(</script>)', lambda m: m.group(1) + b64 + m.group(2), html)
assert n == 1, 'phantom marker not found in ' + a.html
open(a.html, 'w').write(new)
print('wrote', a.html)

# regenerate the GitHub Pages wrapper (index.html next to the snippet)
page = os.path.join(os.path.dirname(a.html), 'index.html')
if os.path.exists(page):
    head = open(page).read().split('<body>\n')[0] + '<body>\n'
    open(page, 'w').write(head + new + '\n</body>\n</html>\n')
    print('wrote', page)
