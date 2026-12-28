# Paired speech-recognition context diagnostic

The original default-sandbox synthesis attempt reported success but produced a zero-frame audio file. No recognition took place. That invalid attempt is preserved. A separately reviewed file-only re-freeze verified ten complete nonzero PCM clips before recognition, without changing text, voice, rate, order or scoring. Each arm received the identical hashed clip; there were five AB and five BA pairs. The authorized standalone test app used Apple on-device recognition only. No mic, playback, Gemma, canvas action or held-out data.

| Metric | Baseline context | Bounded hints |
| --- | ---: | ---: |
| Word-exact finals | 2/10 | 3/10 |
| Word-exact positive requests | 2/5 | 2/5 |
| Word errors / reference words | 19/81 | 13/81 |
| Controls with all protected spans intact | 1/5 | 2/5 |
| Median launch-to-exit | 339.297 ms | 339.565 ms |

Hints restored the `Cache Shard` label and both intended endpoint identities in one arrow command; its caption remained wrong. Three protected controls still failed in both arms. The hint arm did not introduce a new protected-role substitution, but did drop a previously transcribed article on one positive example. All 20 calls returned finals. The frozen bar was not met. Do not add the hint policy or claim microphone, end-to-end, or release acceptance.
