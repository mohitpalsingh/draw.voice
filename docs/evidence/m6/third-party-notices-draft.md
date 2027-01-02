# Third-party notices inventory (draft)

**Status: draft inventory, not a distributable NOTICE file.** It records what the
two M6 Python environments themselves declare about licensing. No legal review,
no upstream-text verification and no redistribution approval is implied. This
file was produced read-only: no package was installed, upgraded or changed.

Date: 2 January 2027 (UTC). Target: CPython 3.13, macOS 27 arm64.

## Scope and sources

| Input | Value |
| --- | --- |
| Renderer lock | `requirements-renderer-macos-arm64.lock`, SHA-256 `516aeb5908fd39c9f1f8e3398ef36e8d3379d105825d268bf690ad861fe734a0`, 65 pins |
| Worker lock | `requirements-worker-macos-arm64.lock`, SHA-256 `a60937c6d29bfa82f9d71fde9237c59c57aa2afcf8ff3f06421338493048221d`, 9 pins |
| Renderer installed metadata | `draw.voice/.venv/lib/python3.13/site-packages/*.dist-info` (65) |
| Worker installed metadata | `~/Library/Application Support/draw.voice/runtime-v1/litert-venv/lib/python3.13/site-packages/*.dist-info` (9) |
| App licence | repository `LICENSE` (MIT, Copyright (c) 2026 Mohit Pal Singh) |

The lock name set and the installed dist-info name set match exactly in both
environments (65/65 and 9/9; no lock-only or installed-only entries). There are
**74 package rows** because `numpy`, `pillow` and `psutil` appear in both
environments and are listed once per environment. **71 of 74** rows ship at
least one licence-like file inside their installed dist-info; the 3 without are
`pyobjc-core`, `ai-edge-litert-sdk-apple-coreai-nightly` and
`litert-lm-api-nightly`, all flagged below.

"License" below is what the installed distribution metadata *records*:
`License-Expression` (SPDX) if present, otherwise the `License` field, otherwise
only an OSI classifier. "License text" is a licence-like file (`LICENSE`,
`COPYING`, `LICENCE`, …) physically present inside that package's `.dist-info`
in the installed environment. Neither column is a legal conclusion: entries with
text still need that text reviewed and copied into the shipped NOTICE, and
entries without text or with a contradictory field are flagged below.

Archive source: `[PyPI wheel]` links the exact release file whose filename and
SHA-256 matched the lock in
[`wheelhouse-availability.md`](wheelhouse-availability.md); `local verified
archive` means the original was already on this machine per
[`offline-wheel-gap.json`](offline-wheel-gap.json) and its index origin was not
re-checked for this draft.

## Inventory

### Renderer environment (65 packages from `requirements-renderer-macos-arm64.lock`)

| Package | Version | License recorded in installed metadata | License text in installed dist-info | Archive source |
| --- | --- | --- | --- | --- |
| addict | 2.4.0 | License field: `UNKNOWN`; classifier: MIT License | `LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/6a/00/b08f23b7d7e1e14ce01419a467b583edbb93c6cdb8654e54a9cc579cd61f/addict-2.4.0-py3-none-any.whl) |
| appdirs | 1.4.4 | License field: `MIT`; classifier: MIT License | `LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/3b/00/2344469e2084fb287c2e0b57b72910309874c3245463acd6cf5e3db69324/appdirs-1.4.4-py2.py3-none-any.whl) |
| asttokens | 3.0.2 | License field: `Apache 2.0` | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/d4/2b/04b8a15f3a1c77bc79ddf5c73875327f34b4fa75982df2b76e45e402d364/asttokens-3.0.2-py3-none-any.whl) |
| attrs | 26.1.0 | `MIT` (SPDX) | `licenses/LICENSE` | local verified archive |
| audioop-lts | 0.2.2 | `PSF-2.0` (SPDX) | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/1b/83/ea581e364ce7b0d41456fb79d6ee0ad482beda61faf0cab20cbd4c63a541/audioop_lts-0.2.2-cp313-abi3-macosx_11_0_arm64.whl) |
| colour | 0.1.5 | License field: `BSD 3-Clause License`; classifier: BSD License | `LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/74/46/e81907704ab203206769dee1385dc77e1407576ff8f50a0681d0a6b541be/colour-0.1.5-py2.py3-none-any.whl) |
| contourpy | 1.4.0 | `BSD-3-Clause` (SPDX) | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/3f/2f/103cdc5b7077cd569989d3ddb99ee3d4e96ee31bde8df2a6e426b2dc6195/contourpy-1.4.0-cp313-cp313-macosx_11_0_arm64.whl) |
| cycler | 0.12.1 | License field: full text (1705 chars); classifier: BSD License | `LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/e7/05/c19819d5e3d95294a6f5947fb9b9629efb316b96de511b418c53d245aae6/cycler-0.12.1-py3-none-any.whl) |
| diskcache | 5.6.4 | License field: `Apache 2.0`; classifier: Apache Software License | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/15/5f/95d2929ca0075b9f0a58661e2b5c3e3eb2f57a934073538655b9dafae726/diskcache-5.6.4-py3-none-any.whl) |
| executing | 2.3.0 | License field: `MIT`; classifier: MIT License | `licenses/LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/4d/dd/8bc67e7d5ffc1d88aa5af511189dfb76dc4e1e5b808fab186146ef2663e5/executing-2.3.0-py3-none-any.whl) |
| fonttools | 4.69.1 | License field: `MIT` | `licenses/LICENSE`, `licenses/LICENSE.external` | [PyPI wheel](https://files.pythonhosted.org/packages/71/66/1724ed27d9e7a3ef3a59706fe94c64bdf207344329f9191248cb910af138/fonttools-4.69.1-cp313-cp313-macosx_10_13_universal2.whl) |
| glcontext | 3.3.0 | License field: `MIT`; classifier: MIT License | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/d1/0a/d09a6089a26e3301f7e9e95b7e43edb8b79fb2aa58682abcbc39bdaf558b/glcontext-3.3.0-cp313-cp313-macosx_11_0_arm64.whl) |
| ipython | 9.19.1 | `BSD-3-Clause` (SPDX) | `licenses/COPYING.rst`, `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/06/1f/e56e6060d8607af0ef806d026914dd8e9ba77c8abd633eef94ce6d9eb529/ipython-9.19.1-py3-none-any.whl) |
| ipython_pygments_lexers | 1.2.0 | `BSD-3-Clause` (SPDX) | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/af/01/dcd28874ec2754588980cba7d957322b08e1ce916373353fa9a41433a979/ipython_pygments_lexers-1.2.0-py3-none-any.whl) |
| isosurfaces | 0.1.2 | License field: `MIT`; classifier: MIT License | `LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/b1/68/d5e9e6e0d6e43107d8393d2ee3d231dbb597bf93052c6f3117b313724980/isosurfaces-0.1.2-py3-none-any.whl) |
| jedi | 0.20.2 | License field: `MIT`; classifier: MIT License | `licenses/AUTHORS.txt`, `licenses/LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/23/e3/9128c281649c71379718df4f3bf56ab9963a328a51ced875182047fb3e92/jedi-0.20.2-py2.py3-none-any.whl) |
| jsonschema | 4.26.0 | `MIT` (SPDX) | `licenses/COPYING` | local verified archive |
| jsonschema-specifications | 2025.9.1 | `MIT` (SPDX) | `licenses/COPYING` | local verified archive |
| kiwisolver | 1.5.1 | License field: full text (3857 chars); classifier: BSD License | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/47/8b/40d33ffd2f378094ed462e9a9a0907e59d4de9845e65a59561272da350d4/kiwisolver-1.5.1-cp313-cp313-macosx_11_0_arm64.whl) |
| manimgl | 1.7.2 | License field: `MIT`; classifier: MIT License | `LICENSE.md` | [PyPI wheel](https://files.pythonhosted.org/packages/92/44/b692e4c666370714cff9ce7d54bc405fa9b5efa00db1c5abaf38e8b74f80/manimgl-1.7.2-py3-none-any.whl) |
| ManimPango | 0.7.1 | License field: `MIT` | `licenses/LICENSE`, `licenses/LICENSE.bin` | [PyPI wheel](https://files.pythonhosted.org/packages/35/53/b8f2feb432bc99d4972ddea7665b7b7c9bed026f6cc89ad07d437c0eb6db/manimpango-0.7.1-cp313-cp313-macosx_11_0_arm64.whl) |
| mapbox_earcut | 2.1.0 | Classifier only: ISC License (ISCL) | `licenses/LICENSE.md` | [PyPI wheel](https://files.pythonhosted.org/packages/b1/c7/34fc86374e487adeae197f42883664abe72c48663e9d106b6b431645d053/mapbox_earcut-2.1.0-cp313-cp313-macosx_11_0_arm64.whl) |
| markdown-it-py | 4.4.0 | Classifier only: MIT License | `licenses/LICENSE`, `licenses/LICENSE.markdown-it` | local verified archive |
| matplotlib | 3.11.2 | License field: full text (74719 chars); classifier: Python Software Foundation License | `LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/a9/29/2a47b700545aca050e0ed73c89ba21e08407e11f5f42a567421b220de6c1/matplotlib-3.11.2-cp313-cp313-macosx_11_0_arm64.whl) |
| matplotlib-inline | 0.2.2 | `BSD-3-Clause` (SPDX) | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/41/09/5b161152e2d90f7b87f781c2e1267494aef9c32498df793f73ad0a0a494a/matplotlib_inline-0.2.2-py3-none-any.whl) |
| mdurl | 0.1.2 | Classifier only: MIT License | `LICENSE` | local verified archive |
| moderngl | 5.13.0 | License field: `MIT`; classifier: MIT License | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/f5/d9/20b29f42c93be74b1d1e75671da5f0a810570083957c249d7841debd0e6f/moderngl-5.13.0-cp313-cp313-macosx_11_0_arm64.whl) |
| moderngl-window | 3.1.1 | Classifier only: MIT License | `LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/23/41/d3503f07de8ad3597165f88b07e1064629f82e65385c4307875b2f6b137f/moderngl_window-3.1.1-py3-none-any.whl) |
| mpmath | 1.3.0 | License field: `BSD`; classifier: BSD License | `LICENSE` | local verified archive |
| numpy | 2.5.5 | `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0` (SPDX) | 17 files under `licenses/` | local verified archive |
| packaging | 26.4 | `Apache-2.0 OR BSD-2-Clause` (SPDX) | `licenses/LICENSE`, `licenses/LICENSE.APACHE`, `licenses/LICENSE.BSD` | local verified archive |
| parso | 0.8.8 | License field: `MIT`; classifier: MIT License | `AUTHORS.txt`, `LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/3f/fc/0a927d03596f10033d4c46170e06428475e2c805dcd374c1ddb605c561cf/parso-0.8.8-py2.py3-none-any.whl) |
| pexpect | 4.9.0 | License field: `ISC license`; classifier: ISC License (ISCL) | `LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/9e/c3/059298687310d527a58bb01f3b1965787ee3b40dce76752eda8b44e9a2c5/pexpect-4.9.0-py2.py3-none-any.whl) |
| pillow | 13.0.0 | `MIT-CMU` (SPDX) | `licenses/LICENSE` | local verified archive |
| prompt_toolkit | 3.0.53 | Classifier only: BSD License | `licenses/AUTHORS.rst`, `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/54/6f/84908cad2d6aa5144abcf7b42709fe4fdb459bc640ec7ac5786e7693dabc/prompt_toolkit-3.0.53-py3-none-any.whl) |
| psutil | 7.2.2 | License field: `BSD-3-Clause` | `LICENSE` | local verified archive |
| ptyprocess | 0.7.0 | License field: `UNKNOWN`; classifier: ISC License (ISCL) | `LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/22/a6/858897256d0deac81a172289110f31629fc4cee19b6f01283303e18c8db3/ptyprocess-0.7.0-py2.py3-none-any.whl) |
| pure_eval | 0.2.4 | License field: `MIT`; classifier: MIT License | `licenses/LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/6d/18/83376915176eb058cb86470eb7396388a13350b09a8f233a79303bbcbc5b/pure_eval-0.2.4-py3-none-any.whl) |
| pydub | 0.25.1 | License field: `MIT`; classifier: MIT License | `AUTHORS`, `LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/a6/53/d78dc063216e62fc55f6b2eebb447f6a4b0a59f55c8406376f76bf959b08/pydub-0.25.1-py2.py3-none-any.whl) |
| pyglet | 2.1.19 | **not declared in metadata** | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/75/f7/e5c199eb9c5cb3aae817f9102ba6c64f0c82fd4eb69a5d13dc0b1bc98ec0/pyglet-2.1.19-py3-none-any.whl) |
| pyglm | 2.8.5 | `Zlib AND MIT` (SPDX) | `licenses/COPYING`, `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/58/16/1ba16aadddd9d0681151f4eda3ee5b471fd90fb36ff69f5d37c7ced2dd9d/pyglm-2.8.5-cp313-cp313-macosx_11_0_arm64.whl) |
| Pygments | 2.21.1 | `BSD-2-Clause` (SPDX) | `licenses/AUTHORS`, `licenses/LICENSE` | local verified archive |
| pyobjc-core | 13.1 | License field: `MIT` | **none in dist-info** | [PyPI wheel](https://files.pythonhosted.org/packages/72/7b/a7302a7acbca02a4ee074825ce03a4dafac769f2a7ab147d6eb45181a9b6/pyobjc_core-13.1-cp313-cp313-macosx_10_13_universal2.whl) |
| pyobjc-framework-Cocoa | 13.1 | License field: `MIT` | `licenses/LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/f5/71/afdc9f7c89a5448538ce362c2d4d4592669fe2e13367be84cdd70a0d8ca1/pyobjc_framework_cocoa-13.1-cp313-cp313-macosx_10_13_universal2.whl) |
| pyobjc-framework-Quartz | 13.1 | License field: `MIT` | `licenses/LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/8c/15/6e0152b49d00468f98efe8113df47889974d8031233f99afd3bb57fa0c4a/pyobjc_framework_quartz-13.1-cp313-cp313-macosx_10_13_universal2.whl) |
| PyOpenGL | 4.0.0 | `BSD-3-Clause` (SPDX) | `licenses/license.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/77/72/1cad445768bc91a4da0f7e52dfaf3acca1af279e7028beb7972cff4d1605/pyopengl-4.0.0-py3-none-any.whl) |
| pyparsing | 3.3.4 | `MIT` (SPDX) | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/ec/8b/ce4d6756098c77d74e9a6d7c9c3f705d72c66f9e05f4af7a0305c6a2dbb3/pyparsing-3.3.4-py3-none-any.whl) |
| pyperclip | 1.11.0 | License field: `BSD`; classifier: BSD License | `licenses/AUTHORS.txt`, `licenses/LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/df/80/fc9d01d5ed37ba4c42ca2b55b4339ae6e200b456be3a1aaddf4a9fa99b8c/pyperclip-1.11.0-py3-none-any.whl) |
| python-dateutil | 4.0.0 | `BSD-3-Clause` (SPDX) | `licenses/AUTHORS.md`, `licenses/LICENSE` | local verified archive |
| PyYAML | 6.0.5 | License field: `MIT`; classifier: MIT License | `licenses/LICENSE` | local verified archive |
| referencing | 0.37.0 | `MIT` (SPDX) | `licenses/COPYING` | local verified archive |
| rich | 15.0.0 | License field: `MIT`; classifier: MIT License | `licenses/LICENSE` | local verified archive |
| rpds-py | 2026.9.1 | `MIT` (SPDX) | `licenses/LICENSE` | local verified archive |
| scipy | 1.18.1 | License field: full text (55281 chars); classifier: BSD License | `LICENSE.txt` | local verified archive |
| screeninfo | 0.9.0 | `MIT` (SPDX) | `licenses/LICENSE.md` | [PyPI wheel](https://files.pythonhosted.org/packages/3b/d4/aaef6db89fae09791e36c2faa751ea0412dea7e0fba79f7c5a667ce4c1ae/screeninfo-0.9.0-py3-none-any.whl) |
| setuptools | 80.9.0 | `MIT` (SPDX) | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/a3/dc/17031897dae0efacfea57dfd3a82fdd2a2aeb58e0ff71b77b87e44edc772/setuptools-80.9.0-py3-none-any.whl) |
| skia-pathops | 0.9.2 | License field: `BSD-3-Clause`; classifier: BSD License | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/75/10/45af3ea2dee706a340601da315e450c449f76aaa18651cfe2677b0c65161/skia_pathops-0.9.2-cp310-abi3-macosx_10_9_universal2.whl) |
| stack-data | 0.6.3 | License field: `MIT`; classifier: MIT License | `LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/f1/7b/ce1eafaf1a76852e2ec9b22edecf1daa58175c090266e9f6c64afcd81d91/stack_data-0.6.3-py3-none-any.whl) |
| svgelements | 1.9.6 | License field: `MIT`; classifier: MIT License | `LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/48/2c/6c9bb53db56c8a12a736d2158a8b842a5993b96daabc29d90a098e840280/svgelements-1.9.6-py2.py3-none-any.whl) |
| sympy | 1.14.0 | License field: `BSD`; classifier: BSD License | `licenses/AUTHORS`, `licenses/LICENSE` | local verified archive |
| tqdm | 4.70.2 | License field: `MPL-2.0 AND MIT` | `licenses/LICENCE` | local verified archive |
| traitlets | 5.16.1 | License field: full text (1767 chars); classifier: BSD License | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/ad/66/0d785f0bc5e4315a96c989bb476d0fc07ea4f85132550c7b156ca2035d52/traitlets-5.16.1-py3-none-any.whl) |
| tzdata | 2026.6 | License field: `Apache-2.0` | `licenses/LICENSE`, `licenses/licenses/LICENSE_APACHE` | local verified archive |
| validators | 0.36.0 | License field: `MIT`; classifier: MIT License | `licenses/LICENSE.txt` | [PyPI wheel](https://files.pythonhosted.org/packages/d5/ce/fc5090ea3789bdfd22e90f2515b237194c5dacfc8f26d2082a0b50b2ca86/validators-0.36.0-py3-none-any.whl) |
| wcwidth | 0.9.6 | Classifier only: MIT License | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/68/30/899d780b74db3c81ab3ccf0d9b33e9c0ece66d44ef339d57522a27e73d97/wcwidth-0.9.6-cp310-abi3-macosx_11_0_arm64.whl) |

### Worker environment (9 packages from `requirements-worker-macos-arm64.lock`)

| Package | Version | License recorded in installed metadata | License text in installed dist-info | Archive source |
| --- | --- | --- | --- | --- |
| ai-edge-litert-sdk-apple-coreai-nightly | 2.6.0.dev20261218 | License field: `Apache 2.0`; classifier: Apache Software License | **none in dist-info** | local verified archive |
| coreai-core | 1.0.0 | `BSD-3-Clause` (SPDX) | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/23/0c/3b39bdc01479d445bcc0baf5ac89b6645eec1985f42bedb962f63201418b/coreai_core-1.0.0-cp313-cp313-macosx_26_0_arm64.whl) |
| litert-lm-api-nightly | 0.21.0.dev20261217 | License field: `Apache-2.0`; classifier: Apache Software License | **none in dist-info** | local verified archive |
| ml_dtypes | 0.6.0 | `Apache-2.0` (SPDX) | `licenses/LICENSE`, `licenses/LICENSE.eigen` | [PyPI wheel](https://files.pythonhosted.org/packages/50/51/fd1582b8f5ed8a9e7be0e161a6ea0dff70cb280479a12178df0b3a72700e/ml_dtypes-0.6.0-cp313-cp313-macosx_10_13_universal2.whl) |
| numpy | 2.5.5 | `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0` (SPDX) | 17 files under `licenses/` | local verified archive |
| pillow | 13.0.0 | `MIT-CMU` (SPDX) | `licenses/LICENSE` | local verified archive |
| psutil | 7.2.2 | License field: `BSD-3-Clause` | `LICENSE` | local verified archive |
| typing_extensions | 4.16.0 | `PSF-2.0` (SPDX) | `licenses/LICENSE` | local verified archive |
| yuvio | 1.6 | Classifier only: MIT License | `licenses/LICENSE` | [PyPI wheel](https://files.pythonhosted.org/packages/65/20/4738e1bae06f61833499b6119a0d779acd50131b847ab6dd98a5e324d282/yuvio-1.6-py3-none-any.whl) |

## Entries that still need upstream text or verification

These are the rows where the local record is incomplete or contradictory. None
of them is a finding that the licence is wrong; each is a gap the release
NOTICE must close from upstream before redistribution.

| Package | Version | Gap |
| --- | --- | --- |
| `pyobjc-core` | 13.1 | Metadata says `MIT`, but **no licence file ships inside the wheel** (only package). Pull the MIT text and copyright line from the upstream pyobjc project; the sibling `pyobjc-framework-Cocoa` / `-Quartz` wheels do ship `licenses/LICENSE.txt`. |
| `ai-edge-litert-sdk-apple-coreai-nightly` | 2.6.0.dev20261218 | `License: Apache 2.0` + Apache classifier, **no licence text in dist-info**, nightly package, no public release page established. Need the exact upstream notice for this build. |
| `litert-lm-api-nightly` | 0.21.0.dev20261217 | `License: Apache-2.0` + Apache classifier, **no licence text in dist-info**, nightly package, no public release page established. Need the exact upstream notice for this build. |
| `addict` | 2.4.0 | Metadata `License` field is literally `UNKNOWN`; MIT only from the classifier. `LICENSE` ships inside the wheel — read it and record the real copyright line. |
| `ptyprocess` | 0.7.0 | Metadata `License` field is literally `UNKNOWN`; ISC only from the classifier. `LICENSE` ships inside the wheel — read it and record the real copyright line. |
| `pyglet` | 2.1.19 | Metadata declares **no licence** (no expression, no field, no classifier); only `licenses/LICENSE` ships. Read the shipped text to identify it (do not infer from the project name). |
| `mapbox_earcut` | 2.1.0 | No licence field; ISC from classifier only. `licenses/LICENSE.md` ships. |
| `markdown-it-py` | 4.4.0 | No licence field; MIT from classifier only. Ships `licenses/LICENSE` **and** `licenses/LICENSE.markdown-it` (bundled upstream project) — include both texts. |
| `mdurl` | 0.1.2 | No licence field; MIT from classifier only. `LICENSE` ships. |
| `moderngl-window` | 3.1.1 | No licence field; MIT from classifier only. `LICENSE` ships. |
| `prompt_toolkit` | 3.0.53 | No licence field; BSD from classifier only. Ships `licenses/LICENSE` + `AUTHORS.rst`. |
| `wcwidth` | 0.9.6 | No licence field; MIT from classifier only. `licenses/LICENSE` ships. |
| `yuvio` | 1.6 | No licence field; MIT from classifier only. `licenses/LICENSE` ships. |
| `cycler`, `kiwisolver`, `matplotlib`, `scipy`, `traitlets` | as listed | No SPDX expression; the `License` metadata field embeds the full text (1,705 / 3,857 / 74,719 / 55,281 / 1,767 chars) plus a licence file. Prefer the shipped file and the classifier when composing NOTICE; matplotlib's classifier is the PSF licence and its `LICENSE` covers bundled third-party components. |
| `mpmath`, `sympy` | 1.3.0, 1.14.0 | Field/classifier only says `BSD`; the shipped `LICENSE` must be read to state the exact variant and copyright line. |
| `pyperclip` | 1.11.0 | Field/classifier only says `BSD`; shipped `licenses/LICENSE.txt` must be read for the exact variant. |
| `colour` | 0.1.5 | Field says `BSD 3-Clause License`, classifier says only `BSD`; `LICENSE.txt` ships — confirm. |

## Bundled third-party code carried inside wheel licences

These wheels ship components beyond their own project; the bundled notice text
is the only record available locally and must be carried into any redistribution
of those wheel contents.

- `ManimPango` 0.7.1 — `licenses/LICENSE.bin` is a 3,208-line binary-distribution
  notice listing bundled native libraries: Cairo (LGPL-2.1 + MPL-1.1), Pango
  (LGPL), Expat (MIT), libffi (MIT), fontconfig (MIT), FreeType (FreeType
  Project Licence), fribidi (LGPL-2.1), glib (LGPL-2.1), harfbuzz (Old MIT),
  pixman (MIT), libpng (libpng Licence). **This is the largest review item in
  the renderer environment: LGPL/MPL obligations on bundled binaries need a
  human licence review, not just a notice copy.**
- `numpy` 2.5.5 — 17 licence files under `licenses/` (numpy `LICENSE.txt` plus
  libdivide, pythoncapi-compat, highway, dragon4, x86-simd-sort, svml,
  pocketfft, lapack_lite, `ma`, `random` and its generators); SPDX expression
  `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`. Present in both
  environments.
- `packaging` 26.4 — `Apache-2.0 OR BSD-2-Clause`; ships `LICENSE`,
  `LICENSE.APACHE`, `LICENSE.BSD` (dual licence, include both).
- `pyglm` 2.8.5 — `Zlib AND MIT`; ships `licenses/COPYING` and `licenses/LICENSE`.
- `tqdm` 4.70.2 — field `MPL-2.0 AND MIT`; ships `licenses/LICENCE`. MPL-2.0 is
  the one file-level copyleft term in the renderer environment — review.
- `ml_dtypes` 0.6.0 — `Apache-2.0` plus `licenses/LICENSE.eigen` (bundled
  Eigen notice). Include both texts.
- `fonttools` 4.69.1 — `licenses/LICENSE` plus `licenses/LICENSE.external`
  (SIL Open Font Licence 1.1 test fonts: Lobster etc.). Flag for review: SIL OFL
  fonts shipped for testing.
- `ipython` 9.19.1 — `licenses/LICENSE` and `licenses/COPYING.rst`.
- `tzdata` 2026.6 — `licenses/LICENSE` and `licenses/licenses/LICENSE_APACHE`
  (IANA tz database files; public-domain basis plus Apache file).
- `audioop-lts` 0.2.2 and `typing_extensions` 4.16.0 — `PSF-2.0`; each ships
  `licenses/LICENSE` (Python Software Foundation licence text).
- `setuptools` 80.9.0 — MIT; ships `licenses/LICENSE`.
- `Pygments` 2.21.1 — `BSD-2-Clause`; ships `AUTHORS` + `LICENSE`.
- `pyobjc-framework-Cocoa` / `-Quartz` 13.1 — `licenses/LICENSE.txt` notes
  "libffi-src is a separate product with its own license"; verify whether
  libffi is bundled in the wheel before redistribution.
- `ipython_pygments_lexers` 1.2.0, `matplotlib-inline` 0.2.2, `contourpy` 1.4.0,
  `screeninfo` 0.9.0, `skia-pathops` 0.9.2 (BSD-3-Clause, Google Inc.),
  `PyOpenGL` 4.0.0 — each ships one licence file; copy it verbatim.

## Model terms and other non-package components

Package metadata does not cover these. Each needs its own review before release
and none of them was verified by this inventory:

1. **Gemma model weights.** `gemma-4-E2B-it_coreai_4k_32k.litertlm` from the
   LiteRT Community E2B revision
   `c6a1202a829ddd234650c1adaebfa7215c935c8b` (3,199,664,784 bytes, expected
   SHA-256 `219d577d9d0b4c41a73af8adeb9a1762ddab1326183daaf543f8c39bc71a3772`
   per `docs/M6-PROVENANCE.md`). The model's own licence/acceptable-use terms
   are upstream to this repo and are **not** recorded in any wheel metadata;
   fetch the exact terms at the pinned revision and have the owner accept them
   before distributing or provisioning. Whether the app may copy
   operator-supplied weights is also an open question.
2. **Nightly LiteRT packages** (`ai-edge-litert-sdk-apple-coreai-nightly`,
   `litert-lm-api-nightly`). Nightly builds with no bundled notice text and no
   established public release page (see gap table above). Apache-2.0 is claimed
   by metadata only; the corresponding source offer/notice needs owner review.
3. **coreai-core 1.0.0.** `BSD-3-Clause`; installed `licenses/LICENSE`
   begins `Copyright 2026 Apple Inc.` Include that text. Its lock comment calls
   it a locally built wheel; the PyPI copy has the same digest (see
   `wheelhouse-availability.md`) — provenance acceptance is an owner decision.
4. **Toolchain and interpreter (external prerequisites, not bundled).** CPython
   3.13 (PSF licence), `uv`, Xcode CLT / Apple Swift runtime, and macOS system
   frameworks (AppKit/Cocoa, Quartz via pyobjc) are obtained separately by the
   operator per `docs/M6-PROVENANCE.md`. Confirm what, if anything, the release
   bundle redistributes for each.
5. **App-owned artifacts.** The MIT app licence (`LICENSE`), the Swift native
   speech helper built from this repository, and `docs/example.svg` are project
   files, not third-party entries; confirm the helper links no external
   libraries whose terms are missing from this inventory.

## Not done here

- No NOTICE/LICENSES file was assembled; no licence text was copied or
  truncated from any wheel.
- No installed wheel or dist-info was modified, and nothing was installed.
- No upstream repository, PyPI project page or model card was read for licence
  confirmation except the installed METADATA and the licence files listed.
- The exact `numpy` file list, the `ManimPango` bundled-component list and all
  counts come from a read-only inventory JSON written to a session temp
  directory under `$TMPDIR` (deleted after this draft) and summarised above;
  the shipped NOTICE must still be generated from the verified wheel archives
  themselves.
