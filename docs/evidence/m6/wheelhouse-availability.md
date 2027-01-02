# M6 offline wheelhouse availability: public-index check

**Status: read-only availability research. Not an installation, not a wheel
bundle, and not release credit.** Nothing was installed; no wheelhouse or
virtualenv was written; the app, model and microphone were not run. Each
candidate archive was downloaded to a private directory under `$TMPDIR`,
hashed, inspected and deleted.

Generated (UTC): 2027-01-02T13:36:13Z. Target: CPython 3.13, macOS 27 arm64. Companion
machine-readable file: [`wheelhouse-availability.json`](wheelhouse-availability.json).

## Summary

The [gap manifest](offline-wheel-gap.json) listed 48 missing original archives
(45 renderer, 3 worker). Checked against PyPI:

- **Obtainable: 48 of 48** (renderer 45/45, worker 3/3).
- **Not obtainable: 0**.
- For each obtainable wheel the PyPI file has the **exact target filename**,
  its index SHA-256 is in the lock's permitted digest set (and equals the
  `target_archive_sha256` wherever the manifest pinned one), and the
  **downloaded bytes** were SHA-256-hashed to the same value, the archive was
  a valid zip, and the wheel's own `dist-info/METADATA` Name/Version matched
  the requirement.
- Downloads verified and deleted: 48 archives, 62,967,805 bytes; SHA mismatches: 0.

Combined with the originals already on this machine (20 renderer, 6 worker per the gap manifest), a public, byte-verified original now exists for **65/65 renderer** and **9/9 worker** lock pins.

That removes the *missing archive* blocker from M6.0 packaging; it does **not**
close M6.0 or M6.1 (see [gate impact](#what-this-means-for-m60-and-m61)).

## What was checked

Inputs: [offline-wheel-gap.json](offline-wheel-gap.json) (lock SHA-256 renderer
`516aeb5908fd39c9f1f8e3398ef36e8d3379d105825d268bf690ad861fe734a0`, worker `a60937c6d29bfa82f9d71fde9237c59c57aa2afcf8ff3f06421338493048221d`),
the two lock files, and PyPI's public JSON API
(`https://pypi.org/pypi/<name>/<version>/json`). The project documents no other
public release index for these packages, so PyPI was the only index queried;
the two worker nightly packages and other already-local archives were not
re-checked because they were not part of the gap.

Acceptance rules (each candidate had to pass all of them):

1. **Exact filename** equal to the gap manifest's `target_filenames` entry —
   never an sdist, never another wheel tag, never a rebuilt artefact.
2. **Digest**: when `target_archive_sha256` exists for the wheel, the candidate
   SHA-256 must equal it exactly; otherwise it must be one of
   `all_permitted_lock_sha256` (the lock's complete allowed set for that version).
3. **Byte check**: the release file was downloaded to a fresh `mkstemp` file
   under `$TMPDIR`, SHA-256'd, zip-integrity checked, its dist-info
   `METADATA` Name/Version read, and the temp file unlinked immediately.

No sdist or differently tagged file was accepted; the other files a PyPI
release lists (sdists and non-arm64/non-CP313 wheels) were counted per wheel
and ignored. No candidate was yanked.

## Exact commands and scripts

Run from the workspace root; the probe scripts lived in a `mktemp -d` scratch
directory under `$TMPDIR` that was removed after this report was written.

```sh
# 1. lock digests actually on disk (must equal the manifest's lock_sha256)
shasum -a 256 draw.voice/requirements-renderer-macos-arm64.lock \
              draw.voice/requirements-worker-macos-arm64.lock
#   -> 516aeb5908fd39c9f1f8e3398ef36e8d3379d105825d268bf690ad861fe734a0  renderer
#   -> a60937c6d29bfa82f9d71fde9237c59c57aa2afcf8ff3f06421338493048221d  worker

# 2. private scratch dir (deleted at the end)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/dv-wheelprobe.XXXXXX")

# 3. metadata pass: PyPI JSON per missing wheel, exact-filename + digest matching (probe.py, Appendix A)
python3 "$WORK/probe.py"        # -> metadata.json (no wheel bytes downloaded)

# 4. byte pass: download each candidate to $WORK/m6probe-*.whl, sha256, zip check,
#    read dist-info/METADATA, unlink (download_verify.py, Appendix B)
python3 "$WORK/download_verify.py"   # -> verified.json

# 5. render this report and the machine-readable JSON (gen_availability.py, make_md.py)
python3 "$WORK/gen_availability.py"
python3 "$WORK/make_md.py"

# 6. no install, no venv/wheelhouse write, no app/model run; temp dir removed
rm -rf "$WORK"
```

Observed exit: every step printed progress only; final counts are the ones
in this report. No `pip`, `uv`, `setup.sh`, app launcher or git command was run.

## Per-wheel results

### Renderer (45 missing)

| Requirement | Target filename | Status | Source file (PyPI) | SHA-256 (verified bytes) |
| --- | --- | --- | --- | --- |
| `addict==2.4.0` | `addict-2.4.0-py3-none-any.whl` | obtainable (verified) | [addict-2.4.0-py3-none-any.whl](https://files.pythonhosted.org/packages/6a/00/b08f23b7d7e1e14ce01419a467b583edbb93c6cdb8654e54a9cc579cd61f/addict-2.4.0-py3-none-any.whl) | `249bb56bbfd3cdc2a004ea0ff4c2b6ddc84d53bc2194761636eb314d5cfa5dfc` |
| `appdirs==1.4.4` | `appdirs-1.4.4-py2.py3-none-any.whl` | obtainable (verified) | [appdirs-1.4.4-py2.py3-none-any.whl](https://files.pythonhosted.org/packages/3b/00/2344469e2084fb287c2e0b57b72910309874c3245463acd6cf5e3db69324/appdirs-1.4.4-py2.py3-none-any.whl) | `a841dacd6b99318a741b166adb07e19ee71a274450e68237b4650ca1055ab128` |
| `asttokens==3.0.2` | `asttokens-3.0.2-py3-none-any.whl` | obtainable (verified) | [asttokens-3.0.2-py3-none-any.whl](https://files.pythonhosted.org/packages/d4/2b/04b8a15f3a1c77bc79ddf5c73875327f34b4fa75982df2b76e45e402d364/asttokens-3.0.2-py3-none-any.whl) | `9da13157f5b28becde0bd374fc677dcd3c290614264eff096f167c469cd9f933` |
| `audioop-lts==0.2.2` | `audioop_lts-0.2.2-cp313-abi3-macosx_11_0_arm64.whl` | obtainable (verified) | [audioop_lts-0.2.2-cp313-abi3-macosx_11_0_arm64.whl](https://files.pythonhosted.org/packages/1b/83/ea581e364ce7b0d41456fb79d6ee0ad482beda61faf0cab20cbd4c63a541/audioop_lts-0.2.2-cp313-abi3-macosx_11_0_arm64.whl) | `9a13dc409f2564de15dd68be65b462ba0dde01b19663720c68c1140c782d1d75` |
| `colour==0.1.5` | `colour-0.1.5-py2.py3-none-any.whl` | obtainable (verified) | [colour-0.1.5-py2.py3-none-any.whl](https://files.pythonhosted.org/packages/74/46/e81907704ab203206769dee1385dc77e1407576ff8f50a0681d0a6b541be/colour-0.1.5-py2.py3-none-any.whl) | `33f6db9d564fadc16e59921a56999b79571160ce09916303d35346dddc17978c` |
| `contourpy==1.4.0` | `contourpy-1.4.0-cp313-cp313-macosx_11_0_arm64.whl` | obtainable (verified) | [contourpy-1.4.0-cp313-cp313-macosx_11_0_arm64.whl](https://files.pythonhosted.org/packages/3f/2f/103cdc5b7077cd569989d3ddb99ee3d4e96ee31bde8df2a6e426b2dc6195/contourpy-1.4.0-cp313-cp313-macosx_11_0_arm64.whl) | `196759a3e4db60e1546167e361090ebb6d199aa3aafc9e34ea17a5ac3b23e814` |
| `cycler==0.12.1` | `cycler-0.12.1-py3-none-any.whl` | obtainable (verified) | [cycler-0.12.1-py3-none-any.whl](https://files.pythonhosted.org/packages/e7/05/c19819d5e3d95294a6f5947fb9b9629efb316b96de511b418c53d245aae6/cycler-0.12.1-py3-none-any.whl) | `85cef7cff222d8644161529808465972e51340599459b8ac3ccbac5a854e0d30` |
| `diskcache==5.6.4` | `diskcache-5.6.4-py3-none-any.whl` | obtainable (verified) | [diskcache-5.6.4-py3-none-any.whl](https://files.pythonhosted.org/packages/15/5f/95d2929ca0075b9f0a58661e2b5c3e3eb2f57a934073538655b9dafae726/diskcache-5.6.4-py3-none-any.whl) | `b7e1a5b62f7a3846abce2e809251c681af45e53f6b1f2ef30d354026cdafb622` |
| `executing==2.3.0` | `executing-2.3.0-py3-none-any.whl` | obtainable (verified) | [executing-2.3.0-py3-none-any.whl](https://files.pythonhosted.org/packages/4d/dd/8bc67e7d5ffc1d88aa5af511189dfb76dc4e1e5b808fab186146ef2663e5/executing-2.3.0-py3-none-any.whl) | `736e859c9f8701f11fcf516856f26f562e04776387824b43a35a1dfe21c84122` |
| `fonttools==4.69.1` | `fonttools-4.69.1-cp313-cp313-macosx_10_13_universal2.whl` | obtainable (verified) | [fonttools-4.69.1-cp313-cp313-macosx_10_13_universal2.whl](https://files.pythonhosted.org/packages/71/66/1724ed27d9e7a3ef3a59706fe94c64bdf207344329f9191248cb910af138/fonttools-4.69.1-cp313-cp313-macosx_10_13_universal2.whl) | `c3b749eb66ee30072e35948cdc1b4653eb7dd8bbc155406acfea65e9579a0e1f` |
| `glcontext==3.3.0` | `glcontext-3.3.0-cp313-cp313-macosx_11_0_arm64.whl` | obtainable (verified) | [glcontext-3.3.0-cp313-cp313-macosx_11_0_arm64.whl](https://files.pythonhosted.org/packages/d1/0a/d09a6089a26e3301f7e9e95b7e43edb8b79fb2aa58682abcbc39bdaf558b/glcontext-3.3.0-cp313-cp313-macosx_11_0_arm64.whl) | `a0df74116b8ef166dcd292500c17375cbaf80daeeb2cf83c307ac2fc329cc345` |
| `ipython==9.19.1` | `ipython-9.19.1-py3-none-any.whl` | obtainable (verified) | [ipython-9.19.1-py3-none-any.whl](https://files.pythonhosted.org/packages/06/1f/e56e6060d8607af0ef806d026914dd8e9ba77c8abd633eef94ce6d9eb529/ipython-9.19.1-py3-none-any.whl) | `06158707d8bb83f0bb0f03cc358de185dcf2fe99187bbce03e9971c22616a7c5` |
| `ipython-pygments-lexers==1.2.0` | `ipython_pygments_lexers-1.2.0-py3-none-any.whl` | obtainable (verified) | [ipython_pygments_lexers-1.2.0-py3-none-any.whl](https://files.pythonhosted.org/packages/af/01/dcd28874ec2754588980cba7d957322b08e1ce916373353fa9a41433a979/ipython_pygments_lexers-1.2.0-py3-none-any.whl) | `6e3bff09c54a4f39050fcf99b4da5e07442831ba14cd1d1537728adf5222ad1f` |
| `isosurfaces==0.1.2` | `isosurfaces-0.1.2-py3-none-any.whl` | obtainable (verified) | [isosurfaces-0.1.2-py3-none-any.whl](https://files.pythonhosted.org/packages/b1/68/d5e9e6e0d6e43107d8393d2ee3d231dbb597bf93052c6f3117b313724980/isosurfaces-0.1.2-py3-none-any.whl) | `525a49ba93f4dbc35303cd2faf30976af0f99d9274cfa2787aec016b8ef96c64` |
| `jedi==0.20.2` | `jedi-0.20.2-py2.py3-none-any.whl` | obtainable (verified) | [jedi-0.20.2-py2.py3-none-any.whl](https://files.pythonhosted.org/packages/23/e3/9128c281649c71379718df4f3bf56ab9963a328a51ced875182047fb3e92/jedi-0.20.2-py2.py3-none-any.whl) | `cd9f187fc3e25f7ebe0f512b436369db1f9d8b7c242a0b23159a7c0fd012fb1b` |
| `kiwisolver==1.5.1` | `kiwisolver-1.5.1-cp313-cp313-macosx_11_0_arm64.whl` | obtainable (verified) | [kiwisolver-1.5.1-cp313-cp313-macosx_11_0_arm64.whl](https://files.pythonhosted.org/packages/47/8b/40d33ffd2f378094ed462e9a9a0907e59d4de9845e65a59561272da350d4/kiwisolver-1.5.1-cp313-cp313-macosx_11_0_arm64.whl) | `77a4c8187a5948d7f8795adb765a3c7b553d07d86d88e43038fc32fc1fb9a3f3` |
| `manimgl==1.7.2` | `manimgl-1.7.2-py3-none-any.whl` | obtainable (verified) | [manimgl-1.7.2-py3-none-any.whl](https://files.pythonhosted.org/packages/92/44/b692e4c666370714cff9ce7d54bc405fa9b5efa00db1c5abaf38e8b74f80/manimgl-1.7.2-py3-none-any.whl) | `e2644c93cffd93ea56ddded9c9752b9371f7d2d19e99da5693dd03b2e0d658e4` |
| `manimpango==0.7.1` | `manimpango-0.7.1-cp313-cp313-macosx_11_0_arm64.whl` | obtainable (verified) | [manimpango-0.7.1-cp313-cp313-macosx_11_0_arm64.whl](https://files.pythonhosted.org/packages/35/53/b8f2feb432bc99d4972ddea7665b7b7c9bed026f6cc89ad07d437c0eb6db/manimpango-0.7.1-cp313-cp313-macosx_11_0_arm64.whl) | `4cef48d85d9f68e9b1e5ca114af7904a9ad7831a0daa3781e50bbaf23551997b` |
| `mapbox-earcut==2.1.0` | `mapbox_earcut-2.1.0-cp313-cp313-macosx_11_0_arm64.whl` | obtainable (verified) | [mapbox_earcut-2.1.0-cp313-cp313-macosx_11_0_arm64.whl](https://files.pythonhosted.org/packages/b1/c7/34fc86374e487adeae197f42883664abe72c48663e9d106b6b431645d053/mapbox_earcut-2.1.0-cp313-cp313-macosx_11_0_arm64.whl) | `01e1df4c841ebdccce44e07046e6d23f307019957f69751439da744f7b09a262` |
| `matplotlib==3.11.2` | `matplotlib-3.11.2-cp313-cp313-macosx_11_0_arm64.whl` | obtainable (verified) | [matplotlib-3.11.2-cp313-cp313-macosx_11_0_arm64.whl](https://files.pythonhosted.org/packages/a9/29/2a47b700545aca050e0ed73c89ba21e08407e11f5f42a567421b220de6c1/matplotlib-3.11.2-cp313-cp313-macosx_11_0_arm64.whl) | `2a8285cea8ef4d92aa041d1c33788bcae82248503300f93f1ca2136b9049452f` |
| `matplotlib-inline==0.2.2` | `matplotlib_inline-0.2.2-py3-none-any.whl` | obtainable (verified) | [matplotlib_inline-0.2.2-py3-none-any.whl](https://files.pythonhosted.org/packages/41/09/5b161152e2d90f7b87f781c2e1267494aef9c32498df793f73ad0a0a494a/matplotlib_inline-0.2.2-py3-none-any.whl) | `3c821cf1c209f59fb2d2d64abbf5b23b67bcb2210d663f9918dd851c6da1fcf6` |
| `moderngl==5.13.0` | `moderngl-5.13.0-cp313-cp313-macosx_11_0_arm64.whl` | obtainable (verified) | [moderngl-5.13.0-cp313-cp313-macosx_11_0_arm64.whl](https://files.pythonhosted.org/packages/f5/d9/20b29f42c93be74b1d1e75671da5f0a810570083957c249d7841debd0e6f/moderngl-5.13.0-cp313-cp313-macosx_11_0_arm64.whl) | `b761331c16ceee58139ad51f8d5d72bb95803e58daecc8f217b52c8de24c2812` |
| `moderngl-window==3.1.1` | `moderngl_window-3.1.1-py3-none-any.whl` | obtainable (verified) | [moderngl_window-3.1.1-py3-none-any.whl](https://files.pythonhosted.org/packages/23/41/d3503f07de8ad3597165f88b07e1064629f82e65385c4307875b2f6b137f/moderngl_window-3.1.1-py3-none-any.whl) | `e3b3ac2b4e23afcbfdac1971318a4db893bed3ba6a8fbde3367b1226af39b2e5` |
| `parso==0.8.8` | `parso-0.8.8-py2.py3-none-any.whl` | obtainable (verified) | [parso-0.8.8-py2.py3-none-any.whl](https://files.pythonhosted.org/packages/3f/fc/0a927d03596f10033d4c46170e06428475e2c805dcd374c1ddb605c561cf/parso-0.8.8-py2.py3-none-any.whl) | `240c5454e1bd2bcde472260640c1bd2ca64ca208f9e774296275fe9ee231b98c` |
| `pexpect==4.9.0` | `pexpect-4.9.0-py2.py3-none-any.whl` | obtainable (verified) | [pexpect-4.9.0-py2.py3-none-any.whl](https://files.pythonhosted.org/packages/9e/c3/059298687310d527a58bb01f3b1965787ee3b40dce76752eda8b44e9a2c5/pexpect-4.9.0-py2.py3-none-any.whl) | `7236d1e080e4936be2dc3e326cec0af72acf9212a7e1d060210e70a47e253523` |
| `prompt-toolkit==3.0.53` | `prompt_toolkit-3.0.53-py3-none-any.whl` | obtainable (verified) | [prompt_toolkit-3.0.53-py3-none-any.whl](https://files.pythonhosted.org/packages/54/6f/84908cad2d6aa5144abcf7b42709fe4fdb459bc640ec7ac5786e7693dabc/prompt_toolkit-3.0.53-py3-none-any.whl) | `01c0891d7f9237d5e339f7d3e42cdae80b7534abb1c7c0e3352efba6231492f2` |
| `ptyprocess==0.7.0` | `ptyprocess-0.7.0-py2.py3-none-any.whl` | obtainable (verified) | [ptyprocess-0.7.0-py2.py3-none-any.whl](https://files.pythonhosted.org/packages/22/a6/858897256d0deac81a172289110f31629fc4cee19b6f01283303e18c8db3/ptyprocess-0.7.0-py2.py3-none-any.whl) | `4b41f3967fce3af57cc7e94b888626c18bf37a083e3651ca8feeb66d492fef35` |
| `pure-eval==0.2.4` | `pure_eval-0.2.4-py3-none-any.whl` | obtainable (verified) | [pure_eval-0.2.4-py3-none-any.whl](https://files.pythonhosted.org/packages/6d/18/83376915176eb058cb86470eb7396388a13350b09a8f233a79303bbcbc5b/pure_eval-0.2.4-py3-none-any.whl) | `96cae060a313cfaad51bb761278bfb0e62dc0248d9315a81173752dc546cd37a` |
| `pydub==0.25.1` | `pydub-0.25.1-py2.py3-none-any.whl` | obtainable (verified) | [pydub-0.25.1-py2.py3-none-any.whl](https://files.pythonhosted.org/packages/a6/53/d78dc063216e62fc55f6b2eebb447f6a4b0a59f55c8406376f76bf959b08/pydub-0.25.1-py2.py3-none-any.whl) | `65617e33033874b59d87db603aa1ed450633288aefead953b30bded59cb599a6` |
| `pyglet==2.1.19` | `pyglet-2.1.19-py3-none-any.whl` | obtainable (verified) | [pyglet-2.1.19-py3-none-any.whl](https://files.pythonhosted.org/packages/75/f7/e5c199eb9c5cb3aae817f9102ba6c64f0c82fd4eb69a5d13dc0b1bc98ec0/pyglet-2.1.19-py3-none-any.whl) | `5ba6e8cb0b5ac56a284e43ab411e2bbd504191c32a765abdbd6a6c4b7f1ca317` |
| `pyglm==2.8.5` | `pyglm-2.8.5-cp313-cp313-macosx_11_0_arm64.whl` | obtainable (verified) | [pyglm-2.8.5-cp313-cp313-macosx_11_0_arm64.whl](https://files.pythonhosted.org/packages/58/16/1ba16aadddd9d0681151f4eda3ee5b471fd90fb36ff69f5d37c7ced2dd9d/pyglm-2.8.5-cp313-cp313-macosx_11_0_arm64.whl) | `b697a2026cd922ba611020bd9cdb1a0beb845f0c2e73351ab2e2fa2a88179a11` |
| `pyobjc-core==13.1` | `pyobjc_core-13.1-cp313-cp313-macosx_10_13_universal2.whl` | obtainable (verified) | [pyobjc_core-13.1-cp313-cp313-macosx_10_13_universal2.whl](https://files.pythonhosted.org/packages/72/7b/a7302a7acbca02a4ee074825ce03a4dafac769f2a7ab147d6eb45181a9b6/pyobjc_core-13.1-cp313-cp313-macosx_10_13_universal2.whl) | `1afdf8c1b153c34f21fe1ec55638752bc319e44cc323b56c3ff330e8e2b4b80c` |
| `pyobjc-framework-cocoa==13.1` | `pyobjc_framework_cocoa-13.1-cp313-cp313-macosx_10_13_universal2.whl` | obtainable (verified) | [pyobjc_framework_cocoa-13.1-cp313-cp313-macosx_10_13_universal2.whl](https://files.pythonhosted.org/packages/f5/71/afdc9f7c89a5448538ce362c2d4d4592669fe2e13367be84cdd70a0d8ca1/pyobjc_framework_cocoa-13.1-cp313-cp313-macosx_10_13_universal2.whl) | `a1c1de3cdb469d66a7514a4c038f41eb8410f8ae1bbaf5fc56a297cd1607bf7a` |
| `pyobjc-framework-quartz==13.1` | `pyobjc_framework_quartz-13.1-cp313-cp313-macosx_10_13_universal2.whl` | obtainable (verified) | [pyobjc_framework_quartz-13.1-cp313-cp313-macosx_10_13_universal2.whl](https://files.pythonhosted.org/packages/8c/15/6e0152b49d00468f98efe8113df47889974d8031233f99afd3bb57fa0c4a/pyobjc_framework_quartz-13.1-cp313-cp313-macosx_10_13_universal2.whl) | `a0cedaea6c500fa991c99153a8e6ff6ac9e5ca74269dbda980c81a6216c6461f` |
| `pyopengl==4.0.0` | `pyopengl-4.0.0-py3-none-any.whl` | obtainable (verified) | [pyopengl-4.0.0-py3-none-any.whl](https://files.pythonhosted.org/packages/77/72/1cad445768bc91a4da0f7e52dfaf3acca1af279e7028beb7972cff4d1605/pyopengl-4.0.0-py3-none-any.whl) | `0defe8fb3b230d6e29e19c0527825d2a49bef2837be0c5a0b41885e14b05624f` |
| `pyparsing==3.3.4` | `pyparsing-3.3.4-py3-none-any.whl` | obtainable (verified) | [pyparsing-3.3.4-py3-none-any.whl](https://files.pythonhosted.org/packages/ec/8b/ce4d6756098c77d74e9a6d7c9c3f705d72c66f9e05f4af7a0305c6a2dbb3/pyparsing-3.3.4-py3-none-any.whl) | `908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac` |
| `pyperclip==1.11.0` | `pyperclip-1.11.0-py3-none-any.whl` | obtainable (verified) | [pyperclip-1.11.0-py3-none-any.whl](https://files.pythonhosted.org/packages/df/80/fc9d01d5ed37ba4c42ca2b55b4339ae6e200b456be3a1aaddf4a9fa99b8c/pyperclip-1.11.0-py3-none-any.whl) | `299403e9ff44581cb9ba2ffeed69c7aa96a008622ad0c46cb575ca75b5b84273` |
| `screeninfo==0.9.0` | `screeninfo-0.9.0-py3-none-any.whl` | obtainable (verified) | [screeninfo-0.9.0-py3-none-any.whl](https://files.pythonhosted.org/packages/3b/d4/aaef6db89fae09791e36c2faa751ea0412dea7e0fba79f7c5a667ce4c1ae/screeninfo-0.9.0-py3-none-any.whl) | `067c5b80b46ad51d539a029e173b01aa844c581c3b4f094e77c73fc1f6a72512` |
| `setuptools==80.9.0` | `setuptools-80.9.0-py3-none-any.whl` | obtainable (verified) | [setuptools-80.9.0-py3-none-any.whl](https://files.pythonhosted.org/packages/a3/dc/17031897dae0efacfea57dfd3a82fdd2a2aeb58e0ff71b77b87e44edc772/setuptools-80.9.0-py3-none-any.whl) | `062d34222ad13e0cc312a4c02d73f059e86a4acbfbdea8f8f76b28c99f306922` |
| `skia-pathops==0.9.2` | `skia_pathops-0.9.2-cp310-abi3-macosx_10_9_universal2.whl` | obtainable (verified) | [skia_pathops-0.9.2-cp310-abi3-macosx_10_9_universal2.whl](https://files.pythonhosted.org/packages/75/10/45af3ea2dee706a340601da315e450c449f76aaa18651cfe2677b0c65161/skia_pathops-0.9.2-cp310-abi3-macosx_10_9_universal2.whl) | `c7a925b919c050df1e0545d26a69b64d9c8e1959e4dca73b06df088bf01d30f0` |
| `stack-data==0.6.3` | `stack_data-0.6.3-py3-none-any.whl` | obtainable (verified) | [stack_data-0.6.3-py3-none-any.whl](https://files.pythonhosted.org/packages/f1/7b/ce1eafaf1a76852e2ec9b22edecf1daa58175c090266e9f6c64afcd81d91/stack_data-0.6.3-py3-none-any.whl) | `d5558e0c25a4cb0853cddad3d77da9891a08cb85dd9f9f91b9f8cd66e511e695` |
| `svgelements==1.9.6` | `svgelements-1.9.6-py2.py3-none-any.whl` | obtainable (verified) | [svgelements-1.9.6-py2.py3-none-any.whl](https://files.pythonhosted.org/packages/48/2c/6c9bb53db56c8a12a736d2158a8b842a5993b96daabc29d90a098e840280/svgelements-1.9.6-py2.py3-none-any.whl) | `8a5cf2cc066d98e713d5b875b1d6e5eeb9b92e855e835ebd7caab2713ae1dcad` |
| `traitlets==5.16.1` | `traitlets-5.16.1-py3-none-any.whl` | obtainable (verified) | [traitlets-5.16.1-py3-none-any.whl](https://files.pythonhosted.org/packages/ad/66/0d785f0bc5e4315a96c989bb476d0fc07ea4f85132550c7b156ca2035d52/traitlets-5.16.1-py3-none-any.whl) | `f775618166caa0396c8e337099240f2bd3e5e917d203b2e6fbe21a58d3cb1f6b` |
| `validators==0.36.0` | `validators-0.36.0-py3-none-any.whl` | obtainable (verified) | [validators-0.36.0-py3-none-any.whl](https://files.pythonhosted.org/packages/d5/ce/fc5090ea3789bdfd22e90f2515b237194c5dacfc8f26d2082a0b50b2ca86/validators-0.36.0-py3-none-any.whl) | `c52ad00435e385b95fa4d6dd3081cb20c0660e7fd07b214523c8584dd2edba34` |
| `wcwidth==0.9.6` | `wcwidth-0.9.6-cp310-abi3-macosx_11_0_arm64.whl` | obtainable (verified) | [wcwidth-0.9.6-cp310-abi3-macosx_11_0_arm64.whl](https://files.pythonhosted.org/packages/68/30/899d780b74db3c81ab3ccf0d9b33e9c0ece66d44ef339d57522a27e73d97/wcwidth-0.9.6-cp310-abi3-macosx_11_0_arm64.whl) | `588d1eca0332b5032ac36d659a429f6a0ed37e30a9160101d08352568d9f7349` |

### Worker (3 missing)

| Requirement | Target filename | Status | Source file (PyPI) | SHA-256 (verified bytes) |
| --- | --- | --- | --- | --- |
| `coreai-core==1.0.0` | `coreai_core-1.0.0-cp313-cp313-macosx_26_0_arm64.whl` | obtainable (verified) | [coreai_core-1.0.0-cp313-cp313-macosx_26_0_arm64.whl](https://files.pythonhosted.org/packages/23/0c/3b39bdc01479d445bcc0baf5ac89b6645eec1985f42bedb962f63201418b/coreai_core-1.0.0-cp313-cp313-macosx_26_0_arm64.whl) | `c195cad2a9017352023aef1904957a1aa3c47c02f91a95e0133af98b8b1ccc8e` |
| `ml-dtypes==0.6.0` | `ml_dtypes-0.6.0-cp313-cp313-macosx_10_13_universal2.whl` | obtainable (verified) | [ml_dtypes-0.6.0-cp313-cp313-macosx_10_13_universal2.whl](https://files.pythonhosted.org/packages/50/51/fd1582b8f5ed8a9e7be0e161a6ea0dff70cb280479a12178df0b3a72700e/ml_dtypes-0.6.0-cp313-cp313-macosx_10_13_universal2.whl) | `084dfe51a7ad58b171f05115f8226ed4233a454a1611371947e806e76f0c638d` |
| `yuvio==1.6` | `yuvio-1.6-py3-none-any.whl` | obtainable (verified) | [yuvio-1.6-py3-none-any.whl](https://files.pythonhosted.org/packages/65/20/4738e1bae06f61833499b6119a0d779acd50131b847ab6dd98a5e324d282/yuvio-1.6-py3-none-any.whl) | `ed31718a24ef3f4510fd0721262ccd7154d9e075302a001bc671ab64edb7bf55` |

Digest binding detail:

- 8 of 48 wheels carried an explicit `target_archive_sha256`; all matched exactly: `cycler==0.12.1`, `prompt-toolkit==3.0.53`, `pyperclip==1.11.0`, `setuptools==80.9.0`, `wcwidth==0.9.6`, `coreai-core==1.0.0`, `ml-dtypes==0.6.0`, `yuvio==1.6`.
- The other 40 wheels had no per-wheel target digest, so acceptance required the exact
  target filename from the installed wheel tag plus a digest in
  `all_permitted_lock_sha256`. The PyPI file's hash is therefore now the one
  permitted lock digest known to belong to that exact wheel.

## Not obtainable

None — every one of the 48 missing wheels resolved to an accepted original.

## Caveats and owner decisions

1. **`coreai-core==1.0.0` provenance (owner decision).** The worker lock and
   [M6-PROVENANCE](../../M6-PROVENANCE.md) call this pin the locally built
   source-built wheel and say not to rebuild or loosen it. PyPI today hosts a
   project `coreai-core` 1.0.0 (summary "CoreAI high-level Python API.",
   `License-Expression: BSD-3-Clause`, `Requires-Python: <3.16,>=3.11`,
   matching the installed Apple BSD-3-Clause metadata) whose
   `coreai_core-1.0.0-cp313-cp313-macosx_26_0_arm64.whl` has exactly the
   lock digest `c195cad2a9017352023aef1904957a1aa3c47c02f91a95e0133af98b8b1ccc8e`
   and byte size identical to the downloaded file's hash. The bytes are
   therefore identical; only the *source* differs from what the lock comment
   says. Decide whether the public PyPI copy is an acceptable source for this
   pin or whether only the local build may be used; either way keep the
   pinned hash.
2. **The two worker nightlies were already local** and were not
   re-checked here; PyPI availability for them is unknown from this report.
3. **Index state is a snapshot.** Availability and hashes are PyPI's at the
   time of this run; PyPI normally forbids re-uploading a filename, but no
   archival guarantee was checked. Re-run the probe before relying on it
   later.
4. **Licences are not covered here.** See
   [`third-party-notices-draft.md`](third-party-notices-draft.md); notices and
   model terms remain open gates.
5. **Digest ambiguity is resolved only for the target filenames.** For the
   40 wheels without a per-wheel target digest, the report pins the digest of
   the *target* wheel; it makes no claim about the other permitted digests
   in the lock (which belong to other platforms/artefacts).

## What this means for M6.0 and M6.1

- **M6.0 (provenance and packaging).** A complete portable wheel bundle is no
  longer blocked by missing archives: every missing renderer and worker
  original has a public, hash-verified source, and a final manifest can cite a
  public URL + SHA-256 per pin. M6.0 is **not closed**: an authorized party
  still has to assemble the wheelhouse from these originals (not done here —
  writing a wheelhouse was out of scope), finish the third-party notices and
  licence review, resolve the `coreai-core` provenance question, and record
  the model revision/hash/license acceptance.
- **M6.1 (baseline install smoke).** Unchanged and not started here. It still
  needs a frozen candidate bundle/guide, an independent operator clean
  install, offline receipts, and later a second physical Mac for the
  distribution decision, plus explicit model provisioning consent.
- No gate is passed or inferred by this report; it removes exactly one
  prerequisite (missing original archives) from the distribution path.

## Limits

- Read-only: no package installed, no `pip`/`uv`, no venv or wheelhouse
  written, no app/GUI/model/microphone run, nothing staged/committed/pushed.
- Only new files written: this report, its JSON and the notices draft under
  `docs/evidence/m6/`; scratch lived in a `$TMPDIR` directory that was deleted.
- No wheel bytes were kept. The only retained download-derived data are
  SHA-256 digests, sizes and metadata names in the companion JSON.
- PyPI was the only index queried; no other release index was named by the
  project for these packages, and none was tried.

## Appendix A — `probe.py`

```python
#!/usr/bin/env python3
"""Read-only public-index availability probe for M6 missing wheel archives.

Metadata only in this pass: no wheel bytes are downloaded here.
Writes metadata.json next to this script.
"""
import json, os, re, sys, urllib.request, urllib.error

GAP = "$WORKSPACE/draw.voice/docs/evidence/m6/offline-wheel-gap.json"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "metadata.json")
UA = {"User-Agent": "drawvoice-m6-wheel-availability-probe/1 (read-only metadata)"}


def fetch_json(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:  # network error etc.
        return -1, {"_error": repr(e)}


def pypi_json(name, version):
    return fetch_json(f"https://pypi.org/pypi/{name}/{version}/json")


def main():
    gap = json.load(open(GAP))
    result = {"renderer": [], "worker": []}
    for comp in ("renderer", "worker"):
        for e in gap["components"][comp]["missing_original_archives"]:
            req = e["requirement"]
            name, version = req.split("==", 1)
            status, data = pypi_json(name, version)
            rec = {
                "component": comp,
                "requirement": req,
                "pypi_name": name,
                "version": version,
                "target_filenames": e["target_filenames"],
                "target_archive_sha256": e["target_archive_sha256"],
                "all_permitted_lock_sha256": e["all_permitted_lock_sha256"],
                "pypi_http": status,
                "files_for_version": None,
                "candidates": [],
                "other_files_same_version": [],
            }
            if status == 200 and data:
                files = data.get("urls", [])
                rec["files_for_version"] = len(files)
                permitted = set(e["all_permitted_lock_sha256"])
                targets = {t["filename"]: t["sha256"] for t in e["target_archive_sha256"]}
                for f in files:
                    fn = f["filename"]
                    sha = (f.get("digests") or {}).get("sha256")
                    if fn not in e["target_filenames"]:
                        rec["other_files_same_version"].append(fn)
                        continue
                    # target filename matched: check sha acceptance
                    sha_ok_lock = sha in permitted
                    if targets:
                        sha_ok_target = sha == targets.get(fn)
                    else:
                        sha_ok_target = None
                    rec["candidates"].append({
                        "filename": fn,
                        "sha256": sha,
                        "url": f["url"],
                        "size": f.get("size"),
                        "yanked": f.get("yanked", False),
                        "yanked_reason": f.get("yanked_reason"),
                        "upload_time_iso_8601": f.get("upload_time_iso_8601"),
                        "requires_python": f.get("requires_python"),
                        "sha_in_permitted_lock_set": sha_ok_lock,
                        "sha_matches_target_archive": sha_ok_target,
                    })
            elif status == 200:
                rec["files_for_version"] = 0
            result[comp].append(rec)
    json.dump(result, open(OUT, "w"), indent=1)
    for comp in ("renderer", "worker"):
        for r in result[comp]:
            c = [x for x in r["candidates"]]
            tag = "OK" if any(x["sha_in_permitted_lock_set"] and (x["sha_matches_target_archive"] is not False) for x in c) else "NO"
            print(f"{tag:2s} {comp[:3]} {r['requirement']:42s} http={r['pypi_http']:<4} files={r['files_for_version']} cand={len(c)} others={len(r['other_files_same_version'])}")
            for x in c:
                print("      ", x["filename"], x["sha256"][:16], "lock=", x["sha_in_permitted_lock_set"], "tgt=", x["sha_matches_target_archive"], "yank=", x["yanked"], x["size"])


if __name__ == "__main__":
    main()
```

## Appendix B — `download_verify.py`

```python
#!/usr/bin/env python3
"""Download candidate original archives to a private temp dir, verify bytes, delete them.

No install, no extraction to disk, no writes outside this script's temp dir.
For each candidate: stream to temp file, sha256, zip integrity, read
dist-info/METADATA Name+Version from the archive in memory, then unlink.
"""
import hashlib, json, os, tempfile, urllib.request, zipfile, email.parser, io

HERE = os.path.dirname(os.path.abspath(__file__))
META = json.load(open(os.path.join(HERE, "metadata.json")))
OUT = os.path.join(HERE, "verified.json")
UA = {"User-Agent": "drawvoice-m6-wheel-availability-probe/1 (read-only verification)"}


def verify_one(cand, requirement):
    url = cand["url"]
    expected = cand["sha256"]
    info = {
        "url": url,
        "expected_sha256": expected,
        "downloaded_sha256": None,
        "sha_match": False,
        "bytes": 0,
        "zip_ok": False,
        "wheel_metadata_name": None,
        "wheel_metadata_version": None,
        "dist_info_dirs": [],
        "error": None,
    }
    fd, path = tempfile.mkstemp(prefix="m6probe-", suffix=".whl", dir=HERE)
    try:
        h = hashlib.sha256()
        n = 0
        req = urllib.request.Request(url, headers=UA)
        with os.fdopen(fd, "wb") as out, urllib.request.urlopen(req, timeout=120) as r:
            info["http_status"] = getattr(r, "status", None)
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                h.update(chunk)
                n += len(chunk)
        info["bytes"] = n
        info["downloaded_sha256"] = h.hexdigest()
        info["sha_match"] = info["downloaded_sha256"] == expected
        try:
            with zipfile.ZipFile(path) as z:
                bad = z.testzip()
                info["zip_ok"] = bad is None
                if bad is not None:
                    info["zip_first_bad_member"] = bad
                names = z.namelist()
                dis = sorted({nm.split("/")[0] for nm in names if ".dist-info/" in nm})
                info["dist_info_dirs"] = dis
                for d in dis:
                    mp = d + "/METADATA"
                    if mp in names:
                        raw = z.read(mp)
                        msg = email.parser.BytesParser().parse(io.BytesIO(raw), headersonly=True)
                        info["wheel_metadata_name"] = str(msg.get("Name"))
                        info["wheel_metadata_version"] = str(msg.get("Version"))
                        break
        except Exception as e:
            info["error"] = f"zip: {e!r}"
    except Exception as e:
        info["error"] = repr(e)
    finally:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
    info["temp_file_deleted"] = not os.path.exists(path)
    return info


def main():
    results = {"renderer": [], "worker": []}
    for comp in ("renderer", "worker"):
        for rec in META[comp]:
            entry = {"component": comp, "requirement": rec["requirement"], "candidates": []}
            for cand in rec["candidates"]:
                v = verify_one(cand, rec["requirement"])
                v["filename"] = cand["filename"]
                entry["candidates"].append(v)
            results[comp].append(entry)
    json.dump(results, open(OUT, "w"), indent=1)
    ok = bad = 0
    for comp in ("renderer", "worker"):
        for e in results[comp]:
            for c in e["candidates"]:
                good = c["sha_match"] and c["zip_ok"] and not c["error"]
                ok += good
                bad += not good
                print(("OK " if good else "BAD"), f"{comp[:3]} {e['requirement']:42s} {c['filename']:80s} {c['downloaded_sha256']} bytes={c['bytes']} zip={c['zip_ok']} meta={c['wheel_metadata_name']}=={c['wheel_metadata_version']} err={c['error']} deleted={c['temp_file_deleted']}")
    print(f"TOTAL ok={ok} bad={bad}")


if __name__ == "__main__":
    main()
```

