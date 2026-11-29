# EPI protocol → image quality simulator

**Live:** https://layerfmri.github.io/epi-quality-simulator/

An interactive teaching / protocol-planning tool. An axial brain slab built from a measured 0.8 mm tissue
segmentation (GM, WM, CSF, fat, other tissue), a field map and a visual-cortex activation t-map is pushed
through a simulated EPI acquisition. Each phase-encode line is acquired at its own echo time, so T2*
blurring, off-resonance distortion, through-plane dropout, partial-Fourier blur, chemically shifted residual
fat, N/2 ghosts and shot-to-shot phase errors emerge from the k-space simulation. Thermal noise (B0, voxel
volume, ADC time, g-factor), physiological noise and a block-design t-map then give SNR, tSNR and
detection power.

Parameters: B0 (3T/7T), 2D multi-slice or 3D-EPI, voxel size, coverage, echo spacing/bandwidth, partial
Fourier, PE direction, in-plane R, multiband (2D) or Rz (3D), segments, TE, TR (or minimum), flip angle
(or Ernst), Nyquist ghost phase error, run length, number of runs averaged and detection threshold. Views: EPI frame + thresholded
activation, noise-free EPI, tSNR, expected t, g-factor, ΔB0 and displacement maps, plus a pinned snapshot
for A/B comparison. Model assumptions and literature values are listed in the app under
*Model & assumptions*.

## Files

- `epi-quality-simulator.html` – self-contained snippet (paste into a WordPress *Custom HTML* block, or open
  directly). No external libraries; the anatomy is embedded as gzip + base64 (~360 kB) and decoded with the
  browser's `DecompressionStream`.
- `index.html` – the same snippet wrapped as a page for GitHub Pages.
- `tools/build_phantom.py` – rebuilds the embedded anatomy from the NIfTI maps and regenerates `index.html`:
  `python3 tools/build_phantom.py path/to/niftis [--slice K]`
  (needs nibabel, numpy, scipy; expects `c1_GM.nii`, `c2_WM.nii`, `c3_CSF.nii`, `c4_Fat.nii`,
  `c5_everytign_else.nii`, `activation.nii`, `warp_field_offresonance.nii` on one grid).

After editing the snippet by hand, regenerate the page with
`{ sed -n 1,9p index.html; cat epi-quality-simulator.html; printf '\n</body>\n</html>\n'; } > /tmp/i.html && mv /tmp/i.html index.html`.

## Android app

**Download:** [epi-quality.apk](https://github.com/layerfMRI/epi-quality-simulator/releases/latest/download/epi-quality.apk)
(latest release; on the phone, allow installing apps from your browser or file manager).

`android/` wraps the page in a minimal offline WebView app (package `org.layerfmri.epiquality`, Android 7+,
no permissions). In the app, the images stay fixed at the top while the controls scroll underneath
(`index.html#app` layout; side by side in landscape).

Build without Android Studio or Gradle (needs Java 11+, curl, unzip):

    android/build_apk.sh        # -> android/build/epi-quality.apk

The first run downloads Android build-tools 34 and platform 34 (~130 MB) into `android/.sdk/` and creates a
signing key `android/keystore.jks` (password from `EPQ_KS_PASS`, default `epiquality`). Both are ignored by
git. Keep the keystore: updates only install over an existing installation if they are signed with the same key.

Related: [EPI k-space sampling viewer](https://layerfmri.github.io/epi-sampling-viewer/).
