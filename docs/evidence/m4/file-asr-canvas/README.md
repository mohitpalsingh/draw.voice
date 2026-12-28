# File-only speech to native canvas, one command

A local synthesized clip of “Draw a box named Relay” was fed to the production Apple on-device US English speech recognition buffer API in an authorized standalone file-only probe. It returned `Draw a box named relay`. The separately instrumented hidden ManimGL test used that final transcript verbatim in the ordinary final-event ingress. Actual local Gemma 4 E2B proposed `BOX relay`; the native renderer presented the frame and there was one true acknowledgment, one new box, one revision and one undo entry. The board was new and isolated.

Worker RPC 1.216 s; final to observed frame 1.388 s, not including speech recognition or startup. Worker peak sampled RSS 3.57 GiB, minimum sampled host headroom proxy 18.83 GiB, no swap growth. The worker exited.

The screenshot's MIC ON indicator reflects the simulated capture session used to replay the real Apple transcript. No hardware mic, speaker playback, user board, or blinded case was used. This is one composed test of real audio, on-device recognition, inference and rendering, not a live input-device test or M4 acceptance.
