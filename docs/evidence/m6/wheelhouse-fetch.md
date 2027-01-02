# M6 wheelhouse staging fetch

**Status: authorized staging fetch, nothing installed.** Under the owner's decision of
2027-01-02 ("Yes — fetch hash-verified originals into a staging wheelhouse for review"),
the 48 missing M6 original wheel archives were downloaded from PyPI into
`.local/wheelhouse-staging/` and hash-checked against the lock files. No package was
installed, no virtualenv was written, no existing verified original was touched, and
nothing was committed.

Generated (UTC): 2027-01-02T13:41:51Z. Target: CPython 3.13, macOS 27 arm64.
Companion machine-readable file: [`wheelhouse-fetch.json`](wheelhouse-fetch.json).

## Result

- **Fetched and hash-verified: 48 of 48** (renderer 45/45, worker 3/3).
- **Unobtainable: 0**; **sha256 mismatches: 0**.
- Bytes staged: 62,967,805 across 48 files in `.local/wheelhouse-staging/renderer/` and `.local/wheelhouse-staging/worker/`.
- Every staged file has the exact target filename and a SHA-256 equal to its lock-permitted
  digest (and equal to `target_archive_sha256` for the 8 wheels that pin one).
- With the 26 originals already verified locally (20 renderer, 6 worker), a verified
  original now exists for **65/65 renderer** and **9/9 worker** lock pins.

## Method

Candidate selection came from the earlier read-only probe in
[`wheelhouse-availability.md`](wheelhouse-availability.md): one PyPI release file per
missing wheel, matched by exact target filename against the gap manifest and by digest
against the lock's permitted set. The fetch script then downloaded each candidate's URL
to a fresh `mkstemp` file under `$TMPDIR`, streaming SHA-256, checked the zip, and only
on an exact digest match `os.replace`d it into the staging folder under its wheel
filename. A digest mismatch would have been deleted and recorded — none occurred.
No sdist, other-tag wheel, or rebuilt artefact was fetched or accepted.

## Exact commands

```sh
# scratch dir (removed at the end)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/dv-wheelfetch.XXXXXX")

# fetch: reads wheelhouse-availability.json, downloads each accepted candidate to
# $TMPDIR, sha256s it, zip-checks it, and moves only exact matches into the staging dir
python3 "$WORK/fetch.py"         # -> $WORK/fetch-result.json, $WORK/fetch.log

# reports (this file, its JSON, and .local/wheelhouse-staging/STAGING.md)
python3 "$WORK/make_fetch_report.py"

rm -rf "$WORK"
```

No `pip`, `uv`, `setup.sh`, app launcher, model or git command was run.

One operational note: the first fetch run was launched in a backgrounded shell and was
terminated after 11 wheels when that shell exited. The script was re-run with a resume
step that skips a file only when the staged copy re-hashes to the expected digest; the
remaining 37 were fetched then. A 0-byte `m6fetch-*.whl` temp file left in `renderer/`
by the killed run was deleted. A final pass re-hashed all 48 staged files on disk:
48 files, 0 mismatches.

## Per-file results

| Component | Requirement | Staged file | Size (bytes) | SHA-256 (of staged bytes) | Source |
| --- | --- | --- | --- | --- | --- |
| renderer | `addict==2.4.0` | `addict-2.4.0-py3-none-any.whl` | 3,832 | `249bb56bbfd3cdc2a004ea0ff4c2b6ddc84d53bc2194761636eb314d5cfa5dfc` | [PyPI](https://files.pythonhosted.org/packages/6a/00/b08f23b7d7e1e14ce01419a467b583edbb93c6cdb8654e54a9cc579cd61f/addict-2.4.0-py3-none-any.whl) |
| renderer | `appdirs==1.4.4` | `appdirs-1.4.4-py2.py3-none-any.whl` | 9,566 | `a841dacd6b99318a741b166adb07e19ee71a274450e68237b4650ca1055ab128` | [PyPI](https://files.pythonhosted.org/packages/3b/00/2344469e2084fb287c2e0b57b72910309874c3245463acd6cf5e3db69324/appdirs-1.4.4-py2.py3-none-any.whl) |
| renderer | `asttokens==3.0.2` | `asttokens-3.0.2-py3-none-any.whl` | 28,702 | `9da13157f5b28becde0bd374fc677dcd3c290614264eff096f167c469cd9f933` | [PyPI](https://files.pythonhosted.org/packages/d4/2b/04b8a15f3a1c77bc79ddf5c73875327f34b4fa75982df2b76e45e402d364/asttokens-3.0.2-py3-none-any.whl) |
| renderer | `audioop-lts==0.2.2` | `audioop_lts-0.2.2-cp313-abi3-macosx_11_0_arm64.whl` | 26,997 | `9a13dc409f2564de15dd68be65b462ba0dde01b19663720c68c1140c782d1d75` | [PyPI](https://files.pythonhosted.org/packages/1b/83/ea581e364ce7b0d41456fb79d6ee0ad482beda61faf0cab20cbd4c63a541/audioop_lts-0.2.2-cp313-abi3-macosx_11_0_arm64.whl) |
| renderer | `colour==0.1.5` | `colour-0.1.5-py2.py3-none-any.whl` | 23,772 | `33f6db9d564fadc16e59921a56999b79571160ce09916303d35346dddc17978c` | [PyPI](https://files.pythonhosted.org/packages/74/46/e81907704ab203206769dee1385dc77e1407576ff8f50a0681d0a6b541be/colour-0.1.5-py2.py3-none-any.whl) |
| renderer | `contourpy==1.4.0` | `contourpy-1.4.0-cp313-cp313-macosx_11_0_arm64.whl` | 285,037 | `196759a3e4db60e1546167e361090ebb6d199aa3aafc9e34ea17a5ac3b23e814` | [PyPI](https://files.pythonhosted.org/packages/3f/2f/103cdc5b7077cd569989d3ddb99ee3d4e96ee31bde8df2a6e426b2dc6195/contourpy-1.4.0-cp313-cp313-macosx_11_0_arm64.whl) |
| renderer | `cycler==0.12.1` | `cycler-0.12.1-py3-none-any.whl` | 8,321 | `85cef7cff222d8644161529808465972e51340599459b8ac3ccbac5a854e0d30` | [PyPI](https://files.pythonhosted.org/packages/e7/05/c19819d5e3d95294a6f5947fb9b9629efb316b96de511b418c53d245aae6/cycler-0.12.1-py3-none-any.whl) |
| renderer | `diskcache==5.6.4` | `diskcache-5.6.4-py3-none-any.whl` | 45,631 | `b7e1a5b62f7a3846abce2e809251c681af45e53f6b1f2ef30d354026cdafb622` | [PyPI](https://files.pythonhosted.org/packages/15/5f/95d2929ca0075b9f0a58661e2b5c3e3eb2f57a934073538655b9dafae726/diskcache-5.6.4-py3-none-any.whl) |
| renderer | `executing==2.3.0` | `executing-2.3.0-py3-none-any.whl` | 29,393 | `736e859c9f8701f11fcf516856f26f562e04776387824b43a35a1dfe21c84122` | [PyPI](https://files.pythonhosted.org/packages/4d/dd/8bc67e7d5ffc1d88aa5af511189dfb76dc4e1e5b808fab186146ef2663e5/executing-2.3.0-py3-none-any.whl) |
| renderer | `fonttools==4.69.1` | `fonttools-4.69.1-cp313-cp313-macosx_10_13_universal2.whl` | 3,754,055 | `c3b749eb66ee30072e35948cdc1b4653eb7dd8bbc155406acfea65e9579a0e1f` | [PyPI](https://files.pythonhosted.org/packages/71/66/1724ed27d9e7a3ef3a59706fe94c64bdf207344329f9191248cb910af138/fonttools-4.69.1-cp313-cp313-macosx_10_13_universal2.whl) |
| renderer | `glcontext==3.3.0` | `glcontext-3.3.0-cp313-cp313-macosx_11_0_arm64.whl` | 9,939 | `a0df74116b8ef166dcd292500c17375cbaf80daeeb2cf83c307ac2fc329cc345` | [PyPI](https://files.pythonhosted.org/packages/d1/0a/d09a6089a26e3301f7e9e95b7e43edb8b79fb2aa58682abcbc39bdaf558b/glcontext-3.3.0-cp313-cp313-macosx_11_0_arm64.whl) |
| renderer | `ipython==9.19.1` | `ipython-9.19.1-py3-none-any.whl` | 649,865 | `06158707d8bb83f0bb0f03cc358de185dcf2fe99187bbce03e9971c22616a7c5` | [PyPI](https://files.pythonhosted.org/packages/06/1f/e56e6060d8607af0ef806d026914dd8e9ba77c8abd633eef94ce6d9eb529/ipython-9.19.1-py3-none-any.whl) |
| renderer | `ipython-pygments-lexers==1.2.0` | `ipython_pygments_lexers-1.2.0-py3-none-any.whl` | 8,746 | `6e3bff09c54a4f39050fcf99b4da5e07442831ba14cd1d1537728adf5222ad1f` | [PyPI](https://files.pythonhosted.org/packages/af/01/dcd28874ec2754588980cba7d957322b08e1ce916373353fa9a41433a979/ipython_pygments_lexers-1.2.0-py3-none-any.whl) |
| renderer | `isosurfaces==0.1.2` | `isosurfaces-0.1.2-py3-none-any.whl` | 11,649 | `525a49ba93f4dbc35303cd2faf30976af0f99d9274cfa2787aec016b8ef96c64` | [PyPI](https://files.pythonhosted.org/packages/b1/68/d5e9e6e0d6e43107d8393d2ee3d231dbb597bf93052c6f3117b313724980/isosurfaces-0.1.2-py3-none-any.whl) |
| renderer | `jedi==0.20.2` | `jedi-0.20.2-py2.py3-none-any.whl` | 4,886,924 | `cd9f187fc3e25f7ebe0f512b436369db1f9d8b7c242a0b23159a7c0fd012fb1b` | [PyPI](https://files.pythonhosted.org/packages/23/e3/9128c281649c71379718df4f3bf56ab9963a328a51ced875182047fb3e92/jedi-0.20.2-py2.py3-none-any.whl) |
| renderer | `kiwisolver==1.5.1` | `kiwisolver-1.5.1-cp313-cp313-macosx_11_0_arm64.whl` | 64,673 | `77a4c8187a5948d7f8795adb765a3c7b553d07d86d88e43038fc32fc1fb9a3f3` | [PyPI](https://files.pythonhosted.org/packages/47/8b/40d33ffd2f378094ed462e9a9a0907e59d4de9845e65a59561272da350d4/kiwisolver-1.5.1-cp313-cp313-macosx_11_0_arm64.whl) |
| renderer | `manimgl==1.7.2` | `manimgl-1.7.2-py3-none-any.whl` | 231,189 | `e2644c93cffd93ea56ddded9c9752b9371f7d2d19e99da5693dd03b2e0d658e4` | [PyPI](https://files.pythonhosted.org/packages/92/44/b692e4c666370714cff9ce7d54bc405fa9b5efa00db1c5abaf38e8b74f80/manimgl-1.7.2-py3-none-any.whl) |
| renderer | `manimpango==0.7.1` | `manimpango-0.7.1-cp313-cp313-macosx_11_0_arm64.whl` | 8,381,601 | `4cef48d85d9f68e9b1e5ca114af7904a9ad7831a0daa3781e50bbaf23551997b` | [PyPI](https://files.pythonhosted.org/packages/35/53/b8f2feb432bc99d4972ddea7665b7b7c9bed026f6cc89ad07d437c0eb6db/manimpango-0.7.1-cp313-cp313-macosx_11_0_arm64.whl) |
| renderer | `mapbox-earcut==2.1.0` | `mapbox_earcut-2.1.0-cp313-cp313-macosx_11_0_arm64.whl` | 66,326 | `01e1df4c841ebdccce44e07046e6d23f307019957f69751439da744f7b09a262` | [PyPI](https://files.pythonhosted.org/packages/b1/c7/34fc86374e487adeae197f42883664abe72c48663e9d106b6b431645d053/mapbox_earcut-2.1.0-cp313-cp313-macosx_11_0_arm64.whl) |
| renderer | `matplotlib==3.11.2` | `matplotlib-3.11.2-cp313-cp313-macosx_11_0_arm64.whl` | 9,306,050 | `2a8285cea8ef4d92aa041d1c33788bcae82248503300f93f1ca2136b9049452f` | [PyPI](https://files.pythonhosted.org/packages/a9/29/2a47b700545aca050e0ed73c89ba21e08407e11f5f42a567421b220de6c1/matplotlib-3.11.2-cp313-cp313-macosx_11_0_arm64.whl) |
| renderer | `matplotlib-inline==0.2.2` | `matplotlib_inline-0.2.2-py3-none-any.whl` | 9,534 | `3c821cf1c209f59fb2d2d64abbf5b23b67bcb2210d663f9918dd851c6da1fcf6` | [PyPI](https://files.pythonhosted.org/packages/41/09/5b161152e2d90f7b87f781c2e1267494aef9c32498df793f73ad0a0a494a/matplotlib_inline-0.2.2-py3-none-any.whl) |
| renderer | `moderngl==5.13.0` | `moderngl-5.13.0-cp313-cp313-macosx_11_0_arm64.whl` | 113,590 | `b761331c16ceee58139ad51f8d5d72bb95803e58daecc8f217b52c8de24c2812` | [PyPI](https://files.pythonhosted.org/packages/f5/d9/20b29f42c93be74b1d1e75671da5f0a810570083957c249d7841debd0e6f/moderngl-5.13.0-cp313-cp313-macosx_11_0_arm64.whl) |
| renderer | `moderngl-window==3.1.1` | `moderngl_window-3.1.1-py3-none-any.whl` | 382,381 | `e3b3ac2b4e23afcbfdac1971318a4db893bed3ba6a8fbde3367b1226af39b2e5` | [PyPI](https://files.pythonhosted.org/packages/23/41/d3503f07de8ad3597165f88b07e1064629f82e65385c4307875b2f6b137f/moderngl_window-3.1.1-py3-none-any.whl) |
| renderer | `parso==0.8.8` | `parso-0.8.8-py2.py3-none-any.whl` | 107,240 | `240c5454e1bd2bcde472260640c1bd2ca64ca208f9e774296275fe9ee231b98c` | [PyPI](https://files.pythonhosted.org/packages/3f/fc/0a927d03596f10033d4c46170e06428475e2c805dcd374c1ddb605c561cf/parso-0.8.8-py2.py3-none-any.whl) |
| renderer | `pexpect==4.9.0` | `pexpect-4.9.0-py2.py3-none-any.whl` | 63,772 | `7236d1e080e4936be2dc3e326cec0af72acf9212a7e1d060210e70a47e253523` | [PyPI](https://files.pythonhosted.org/packages/9e/c3/059298687310d527a58bb01f3b1965787ee3b40dce76752eda8b44e9a2c5/pexpect-4.9.0-py2.py3-none-any.whl) |
| renderer | `prompt-toolkit==3.0.53` | `prompt_toolkit-3.0.53-py3-none-any.whl` | 392,288 | `01c0891d7f9237d5e339f7d3e42cdae80b7534abb1c7c0e3352efba6231492f2` | [PyPI](https://files.pythonhosted.org/packages/54/6f/84908cad2d6aa5144abcf7b42709fe4fdb459bc640ec7ac5786e7693dabc/prompt_toolkit-3.0.53-py3-none-any.whl) |
| renderer | `ptyprocess==0.7.0` | `ptyprocess-0.7.0-py2.py3-none-any.whl` | 13,993 | `4b41f3967fce3af57cc7e94b888626c18bf37a083e3651ca8feeb66d492fef35` | [PyPI](https://files.pythonhosted.org/packages/22/a6/858897256d0deac81a172289110f31629fc4cee19b6f01283303e18c8db3/ptyprocess-0.7.0-py2.py3-none-any.whl) |
| renderer | `pure-eval==0.2.4` | `pure_eval-0.2.4-py3-none-any.whl` | 11,893 | `96cae060a313cfaad51bb761278bfb0e62dc0248d9315a81173752dc546cd37a` | [PyPI](https://files.pythonhosted.org/packages/6d/18/83376915176eb058cb86470eb7396388a13350b09a8f233a79303bbcbc5b/pure_eval-0.2.4-py3-none-any.whl) |
| renderer | `pydub==0.25.1` | `pydub-0.25.1-py2.py3-none-any.whl` | 32,327 | `65617e33033874b59d87db603aa1ed450633288aefead953b30bded59cb599a6` | [PyPI](https://files.pythonhosted.org/packages/a6/53/d78dc063216e62fc55f6b2eebb447f6a4b0a59f55c8406376f76bf959b08/pydub-0.25.1-py2.py3-none-any.whl) |
| renderer | `pyglet==2.1.19` | `pyglet-2.1.19-py3-none-any.whl` | 1,039,437 | `5ba6e8cb0b5ac56a284e43ab411e2bbd504191c32a765abdbd6a6c4b7f1ca317` | [PyPI](https://files.pythonhosted.org/packages/75/f7/e5c199eb9c5cb3aae817f9102ba6c64f0c82fd4eb69a5d13dc0b1bc98ec0/pyglet-2.1.19-py3-none-any.whl) |
| renderer | `pyglm==2.8.5` | `pyglm-2.8.5-cp313-cp313-macosx_11_0_arm64.whl` | 1,316,177 | `b697a2026cd922ba611020bd9cdb1a0beb845f0c2e73351ab2e2fa2a88179a11` | [PyPI](https://files.pythonhosted.org/packages/58/16/1ba16aadddd9d0681151f4eda3ee5b471fd90fb36ff69f5d37c7ced2dd9d/pyglm-2.8.5-cp313-cp313-macosx_11_0_arm64.whl) |
| renderer | `pyobjc-core==13.1` | `pyobjc_core-13.1-cp313-cp313-macosx_10_13_universal2.whl` | 773,640 | `1afdf8c1b153c34f21fe1ec55638752bc319e44cc323b56c3ff330e8e2b4b80c` | [PyPI](https://files.pythonhosted.org/packages/72/7b/a7302a7acbca02a4ee074825ce03a4dafac769f2a7ab147d6eb45181a9b6/pyobjc_core-13.1-cp313-cp313-macosx_10_13_universal2.whl) |
| renderer | `pyobjc-framework-cocoa==13.1` | `pyobjc_framework_cocoa-13.1-cp313-cp313-macosx_10_13_universal2.whl` | 391,768 | `a1c1de3cdb469d66a7514a4c038f41eb8410f8ae1bbaf5fc56a297cd1607bf7a` | [PyPI](https://files.pythonhosted.org/packages/f5/71/afdc9f7c89a5448538ce362c2d4d4592669fe2e13367be84cdd70a0d8ca1/pyobjc_framework_cocoa-13.1-cp313-cp313-macosx_10_13_universal2.whl) |
| renderer | `pyobjc-framework-quartz==13.1` | `pyobjc_framework_quartz-13.1-cp313-cp313-macosx_10_13_universal2.whl` | 213,066 | `a0cedaea6c500fa991c99153a8e6ff6ac9e5ca74269dbda980c81a6216c6461f` | [PyPI](https://files.pythonhosted.org/packages/8c/15/6e0152b49d00468f98efe8113df47889974d8031233f99afd3bb57fa0c4a/pyobjc_framework_quartz-13.1-cp313-cp313-macosx_10_13_universal2.whl) |
| renderer | `pyopengl==4.0.0` | `pyopengl-4.0.0-py3-none-any.whl` | 3,094,556 | `0defe8fb3b230d6e29e19c0527825d2a49bef2837be0c5a0b41885e14b05624f` | [PyPI](https://files.pythonhosted.org/packages/77/72/1cad445768bc91a4da0f7e52dfaf3acca1af279e7028beb7972cff4d1605/pyopengl-4.0.0-py3-none-any.whl) |
| renderer | `pyparsing==3.3.4` | `pyparsing-3.3.4-py3-none-any.whl` | 124,815 | `908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac` | [PyPI](https://files.pythonhosted.org/packages/ec/8b/ce4d6756098c77d74e9a6d7c9c3f705d72c66f9e05f4af7a0305c6a2dbb3/pyparsing-3.3.4-py3-none-any.whl) |
| renderer | `pyperclip==1.11.0` | `pyperclip-1.11.0-py3-none-any.whl` | 11,063 | `299403e9ff44581cb9ba2ffeed69c7aa96a008622ad0c46cb575ca75b5b84273` | [PyPI](https://files.pythonhosted.org/packages/df/80/fc9d01d5ed37ba4c42ca2b55b4339ae6e200b456be3a1aaddf4a9fa99b8c/pyperclip-1.11.0-py3-none-any.whl) |
| renderer | `screeninfo==0.9.0` | `screeninfo-0.9.0-py3-none-any.whl` | 24,544 | `067c5b80b46ad51d539a029e173b01aa844c581c3b4f094e77c73fc1f6a72512` | [PyPI](https://files.pythonhosted.org/packages/3b/d4/aaef6db89fae09791e36c2faa751ea0412dea7e0fba79f7c5a667ce4c1ae/screeninfo-0.9.0-py3-none-any.whl) |
| renderer | `setuptools==80.9.0` | `setuptools-80.9.0-py3-none-any.whl` | 1,201,486 | `062d34222ad13e0cc312a4c02d73f059e86a4acbfbdea8f8f76b28c99f306922` | [PyPI](https://files.pythonhosted.org/packages/a3/dc/17031897dae0efacfea57dfd3a82fdd2a2aeb58e0ff71b77b87e44edc772/setuptools-80.9.0-py3-none-any.whl) |
| renderer | `skia-pathops==0.9.2` | `skia_pathops-0.9.2-cp310-abi3-macosx_10_9_universal2.whl` | 2,897,494 | `c7a925b919c050df1e0545d26a69b64d9c8e1959e4dca73b06df088bf01d30f0` | [PyPI](https://files.pythonhosted.org/packages/75/10/45af3ea2dee706a340601da315e450c449f76aaa18651cfe2677b0c65161/skia_pathops-0.9.2-cp310-abi3-macosx_10_9_universal2.whl) |
| renderer | `stack-data==0.6.3` | `stack_data-0.6.3-py3-none-any.whl` | 24,521 | `d5558e0c25a4cb0853cddad3d77da9891a08cb85dd9f9f91b9f8cd66e511e695` | [PyPI](https://files.pythonhosted.org/packages/f1/7b/ce1eafaf1a76852e2ec9b22edecf1daa58175c090266e9f6c64afcd81d91/stack_data-0.6.3-py3-none-any.whl) |
| renderer | `svgelements==1.9.6` | `svgelements-1.9.6-py2.py3-none-any.whl` | 137,856 | `8a5cf2cc066d98e713d5b875b1d6e5eeb9b92e855e835ebd7caab2713ae1dcad` | [PyPI](https://files.pythonhosted.org/packages/48/2c/6c9bb53db56c8a12a736d2158a8b842a5993b96daabc29d90a098e840280/svgelements-1.9.6-py2.py3-none-any.whl) |
| renderer | `traitlets==5.16.1` | `traitlets-5.16.1-py3-none-any.whl` | 86,211 | `f775618166caa0396c8e337099240f2bd3e5e917d203b2e6fbe21a58d3cb1f6b` | [PyPI](https://files.pythonhosted.org/packages/ad/66/0d785f0bc5e4315a96c989bb476d0fc07ea4f85132550c7b156ca2035d52/traitlets-5.16.1-py3-none-any.whl) |
| renderer | `validators==0.36.0` | `validators-0.36.0-py3-none-any.whl` | 46,040 | `c52ad00435e385b95fa4d6dd3081cb20c0660e7fd07b214523c8584dd2edba34` | [PyPI](https://files.pythonhosted.org/packages/d5/ce/fc5090ea3789bdfd22e90f2515b237194c5dacfc8f26d2082a0b50b2ca86/validators-0.36.0-py3-none-any.whl) |
| renderer | `wcwidth==0.9.6` | `wcwidth-0.9.6-cp310-abi3-macosx_11_0_arm64.whl` | 643,260 | `588d1eca0332b5032ac36d659a429f6a0ed37e30a9160101d08352568d9f7349` | [PyPI](https://files.pythonhosted.org/packages/68/30/899d780b74db3c81ab3ccf0d9b33e9c0ece66d44ef339d57522a27e73d97/wcwidth-0.9.6-cp310-abi3-macosx_11_0_arm64.whl) |
| worker | `coreai-core==1.0.0` | `coreai_core-1.0.0-cp313-cp313-macosx_26_0_arm64.whl` | 21,397,609 | `c195cad2a9017352023aef1904957a1aa3c47c02f91a95e0133af98b8b1ccc8e` | [PyPI](https://files.pythonhosted.org/packages/23/0c/3b39bdc01479d445bcc0baf5ac89b6645eec1985f42bedb962f63201418b/coreai_core-1.0.0-cp313-cp313-macosx_26_0_arm64.whl) |
| worker | `ml-dtypes==0.6.0` | `ml_dtypes-0.6.0-cp313-cp313-macosx_10_13_universal2.whl` | 565,468 | `084dfe51a7ad58b171f05115f8226ed4233a454a1611371947e806e76f0c638d` | [PyPI](https://files.pythonhosted.org/packages/50/51/fd1582b8f5ed8a9e7be0e161a6ea0dff70cb280479a12178df0b3a72700e/ml_dtypes-0.6.0-cp313-cp313-macosx_10_13_universal2.whl) |
| worker | `yuvio==1.6` | `yuvio-1.6-py3-none-any.whl` | 19,508 | `ed31718a24ef3f4510fd0721262ccd7154d9e075302a001bc671ab64edb7bf55` | [PyPI](https://files.pythonhosted.org/packages/65/20/4738e1bae06f61833499b6119a0d779acd50131b847ab6dd98a5e324d282/yuvio-1.6-py3-none-any.whl) |

## Not fetched, and why

- **The 26 already-local originals** (20 renderer, 6 worker, per
  [`offline-wheel-gap.json`](offline-wheel-gap.json)): not in the gap, so not re-fetched and
  not copied into staging. They remain in their existing verified locations, untouched.
- **Unobtainable: none.** All 48 gap wheels resolved to a hash-verified original on PyPI.

## Owner decisions still open

1. **`coreai-core==1.0.0` provenance.** Staged and byte-identical to the lock digest
   `c195cad2a9017352023aef1904957a1aa3c47c02f91a95e0133af98b8b1ccc8e`, but the lock comment
   describes it as a locally built wheel. Decide whether the PyPI copy is an acceptable
   source for this pin; the hash stays the same either way.
2. **Licence/notices review** ([`third-party-notices-draft.md`](third-party-notices-draft.md))
   and the model-terms review for the Gemma LiteRT-LM weights remain open.

## What still stands between here and a release bundle

- This is a staging area; promoting it into the M6 offline wheelhouse (alongside the 26
  local originals) and running the clean-install smoke is separate work, not done here.
- M6.1 still needs a frozen bundle, an independent clean install with offline receipts, and
  later a second physical Mac; the M6.0 native-access gate is unchanged.

## Limits

- No install, no import, no extraction beyond zip integrity, no app/GUI/model/mic run.
- Only new files written: this report, `wheelhouse-fetch.json`, and the staging directory
  (`.local/wheelhouse-staging/` with `renderer/`, `worker/`, `STAGING.md`). No existing file
  was edited; scratch lived under `$TMPDIR` and was deleted.
