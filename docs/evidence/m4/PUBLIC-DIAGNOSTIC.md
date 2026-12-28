# M4 public proposal diagnostic

This was a purposive, public-only comparison on one Mac with one pinned local Gemma 4 E2B worker. It was not the held-out release benchmark. No changes to a board were staged or published. The test intercepted staging, did not render a native frame, and did not access a microphone.

| Output representation | Exact supported proposals | Correct abstain / clarify on controls | Exact total | Median wall time |
| --- | ---: | ---: | ---: | ---: |
| Shipped compact command | 6/6 | 0/8 | 6/14 | 1.131 s |
| Experimental typed roles/intent | 3/6 | 0/8 | 3/14 | 1.206 s |

Both formats proposed an edit on all eight controls. The V5 authority checks or typed adapter blocked those observed control proposals. Separate injected wrong-reply tests still found other V5 unsafe mutations; this small observed cohort does not clear them. The 28 calls used fresh model conversations, with compact first in each pair. All returned within two seconds. Peak worker RSS was 4.05 GiB, minimum host headroom 19.27 GiB, swap growth zero. The owned worker exited.

The typed schema made the output structurally valid, not semantically reliable. It missed one supported stack and drew caption syntax into the target field on caption examples. The result is not evidence against every structured schema, nor a balanced timing benchmark.

A separate scratch lexical probe recovered six historical bare-label positives, but six of 27 adverse phrases also looked like candidate noun labels. Surface words alone do not always disambiguate a name from a style or material. Neither experiment met the M4 release gate. The sealed release set is untouched.

## V6b public clarification attribution

A second frozen public-only diagnostic completed 20 real E2B calls. RPC times were 1.126–1.531 s (median 1.198 s); worker startup was 3.029 s, peak worker RSS 4.05 GiB, minimum host headroom 16.46 GiB and swap growth zero. The owned worker exited. No staged or acknowledged edit, board file change, rendering, microphone access or held-out trial.

- Gemma proposed exactly the intended box on all six previously supported bare-label requests. The stricter host rejected all six. This identifies a compatibility loss in the validator, not a failure of Gemma to identify those labels.
- Both unnamed box and stack requests received guessed names from Gemma. The host instead projected the single label question. Clear one-word answers and a spoken quote-delimited multiword answer projected exact edits; a written quote example received a wrong action from Gemma and was refused.
- Two bare-multiword scoped replies were refused. All four compound or timed continuations and one unscoped label reply were also refused. Independent injected tests separately found the direct named-box and arrow-caption paths could still absorb a second unpunctuated instruction.
- The 3,328-byte request cap was not changed. A populated 14-node/28-edge fixture admitted a scoped request at 3,182 bytes, but representative 18/36 and 24/48 fixtures refused before inference. This is a bounded-context finding, not a claim about every board at those sizes.

Frozen output SHA-256: `0e25e5ead2baba5ece75f922d8ab53919cdca8c0c5bfd69ddc4133650a830132`. Public diagnostic only; independent automatic-edit and recovery gates remain open.

## V7 scoped-context projection

One pinned E2B worker, 17 public read-only calls. Identical V7 compiler in all arms, with full context; kind-only context and the same system instruction; or kind-only context with a shorter label instruction. Five replies were compared across all three arms, and two ordinary contextual edge edits used identical payloads.

- The written-quote failure persisted in all arms. Removing graph labels reduced the hallucinated target but Gemma still proposed an edge relabel; the shorter prompt echoed the text instead of returning the required command.
- The single-word reply worked with full and kind-only context but failed with the shorter prompt. Spoken quote worked in all three. Compound and timing replies were refused by the host in all three despite model proposals. The ordinary contextual edge relabel remained exact at the same edge ID.
- RPC 1.043–1.383 s (median 1.131 s); startup 2.779 s; peak sampled worker RSS 4.04 GiB; minimum host headroom 17.67 GiB; zero swap growth. The owned worker exited. No stage, frame, acknowledgment, microphone or sealed set.
- Do not promote context projection or the shorter prompt on this evidence. Frozen output SHA-256 `8dfc2b4ac5397de88c14fc57ef20078047f71bb4e469d5f41671a89c630e6982`.

## Independent offline dependency witness

A separate cloud-computer scratch experiment used only frozen synthetic fixtures and simulated model proposals. It did not load Gemma, change any application or board, read the sealed suite, or install on the Mac. Verified pinned spaCy 3.8.21 and the publisher-hashed MIT English model en_core_web_sm 3.8.0. Single run with no tuning.

| Input form | Clear requests retained | Adverse no-edit | Median parser and verifier CPU | p95 |
| --- | ---: | ---: | ---: | ---: |
| Typed | 15/26 | 21/22 | 4.69 ms | 8.75 ms |
| Lowercase, no punctuation | 10/26 | 22/22 | 5.67 ms | 31.79 ms |

The preset gate was at least 25/26 clear and 22/22 adverse per form. Typed `Create a ten-node stack` could still be reduced to naming a fixed-three stack `ten-node`; valid directed links also failed. Dependency parses alone are not edit authority, and the proof did not recover useful coverage. Do not add it to draw.voice. The cloud-only hash-verified setup took 495 s; CPU timings do not represent the Mac. Results SHA-256 `6a4997826c51c65251c22c810b3ec5afbb2b27ae7a1d6fb6b7889e392c07486d`.

Official sources: [spaCy 3.8.21](https://pypi.org/project/spacy/3.8.21/) and [English model 3.8.0](https://github.com/explosion/spacy-models/releases/tag/en_core_web_sm-3.8.0).

## Dec 27 explicit known-name reply

Frozen scoped compiler `4379802a`. Independent software review accepted all 16 whole registered values in box and stack scopes, rejected both-side ASCII confusables and checked 1,728 altered-tail proposals. All three prior public panels were unchanged. The full suite ran 318 active checks with six unchanged direct bare-name errors and 20/20 historical.

The preregistered read-only nine-turn model shadow used the pinned E2B with the production request and 2 s guard. The initial restricted run did not read required host memory counters; no worker started. One reviewed execution then completed all nine: 4/5 exact supported proposals (including all three historical slots and Load Balancer), 4/4 no-edit projections. The one miss was a model arrow-relabel proposal for a pending box name; the host refused it. Gemma proposed actions on all four adverse controls, which the host blocked. Frozen 9/9 gate not met.

RPC min/median/max 1.142/1.196/1.260 s, worker ready 4.537 s, sampled worker peak 4.04 GiB, minimum sampled host headroom proxy 16.90 GiB, zero swap growth, worker exited. No board staged or acknowledged, no rendering, actual microphone or held-out inputs. Reviewed result SHA-256 `5455cf1315cc7e97d56d28c1e37445a7072474ce7fe84efe8de070f9608c715d`.
