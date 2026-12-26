# Systems-design vocabulary for draw.voice

This glossary helps the local model recognize the words people use at a whiteboard. It is not a list of allowed object names and does not change what the interpreter can safely draw. It adds context to the prompt, not training to Gemma. A name outside the glossary can still work.

## What the current model-first board can draw

The app sends each eligible finalized instruction to Gemma first, exactly as received. The model returns one box, one three-card stack, one labeled or unlabeled one-way arrow, a new caption for one existing arrow, or no edit. The interpreter checks the result against the transcript and the board before it draws. A term in this glossary does not authorize a second edit, an invented name, a shortcut around a check, or an inferred protocol label.

| Term family | Common words | How to represent it today |
| --- | --- | --- |
| Clients | Client, browser, web client, mobile app, API client | A named box such as `Mobile Client`. |
| Traffic and entry points | DNS, CDN, load balancer, API gateway, reverse proxy, ingress | Distinct named boxes. They are different roles even if one product implements several. |
| Services and workers | API service, backend service, application server, worker, worker pool, scheduler, pod | A named box or an explicitly requested three-card stack. A worker pool's true size is not implied by the stack. |
| State and storage | Cache, Redis, database, DB, PostgreSQL, primary database, read replica, shard, object storage | Distinct verbatim labels. A cache is not automatically the database; a replica is not a shard. |
| Events and messaging | Kafka, broker, topic, partition, producer, consumer, consumer group, consumer worker, RabbitMQ, queue, exchange, binding, dead letter queue | Separate boxes and explicit connections. A Kafka topic, partition and broker are not interchangeable. In RabbitMQ's AMQP 0-9-1 model, exchanges route to queues using bindings. |
| Infrastructure and telemetry | Region, availability zone, VPC, cluster, metrics, logs, traces, collector, monitoring | Names of ordinary objects. Naming a box `VPC` does not make it a container. |

A load balancer distributes incoming traffic, an API gateway is an API-facing entry point, and a reverse proxy relays requests to upstream servers. Use the label the speaker actually gave, not what the app thinks the component should be called. For example, preserve `Gateway`, `Gateway-2` and `API Gateway` as distinct labels.

## Edges: keep direction, action and protocol separate

Name two distinct, uniquely labeled existing endpoints. To create one directed arrow with a caption, say **“Draw an arrow labeled HTTP request from API Gateway to Orders Service.”** To change that arrow's caption, say **“Label the arrow from API Gateway to Orders Service as Place order.”** If more than one arrow matches those ordered endpoints, the app does not guess. A protocol is a literal caption only when you ask for it as a label. The app does not infer a protocol from a service name or silently reduce an unsupported style or two-way request to an ordinary one-way arrow. See the [command reference](COMMANDS.md#gemma-interprets-drawing-requests).

| Meaning a speaker may intend | Examples | What to make explicit |
| --- | --- | --- |
| Request or forwarding | Calls, routes to, forwards to, sends a request to | Explicit source and destination; optional action label if asked. |
| Storage access | Reads from, writes to, invalidates | Decide whether the arrow depicts the client's request or the returned data. These may point in opposite directions. |
| Messaging | Publishes to, subscribes to, consumes from, acknowledges | A producer-to-topic publication, a consumer-to-topic subscription, and topic-to-consumer record flow are different diagrams. Do not infer one from another. |
| Replication | Replicates to, pulls from, copies to, backs up to | The transfer direction can differ from the process that initiates it. A named replica does not imply a connection. |
| Interface or protocol | HTTP, HTTPS, gRPC, WebSocket, AMQP, TCP; also REST and RPC | Store a requested label separately from direction and action. Do not infer a specific protocol from `REST`, `RPC`, a tool name, or adjacent boxes. |

Future visual features could include two-way arrows, queue or database icons, router and decision shapes, groups, deployment boundaries, multiple edits, and explicit replica counts. They are not enabled by this glossary. Excalidraw is a useful design reference: its scene has separate elements, and its arrows have independent endpoint bindings and arrowheads. A label can describe the arrow without changing the connected shapes. That supports keeping connections and their presentation separate from a component's literal name. Excalidraw is not a dependency of draw.voice. See the [feature comparison](EXCALIDRAW-COMPARISON.md) for places where the two differ.

## Speech, budget and tests

- Consider hearing `A P I` for `API`, `G R P C` for `gRPC`, `Postgres` for `PostgreSQL`, or `Rabbit M Q` for `RabbitMQ`. These are recognition cues, not replacements. If the finalized input says `Dee Bee`, the interpreter must not silently label it `DB`. If an endpoint is absent or ambiguous, do not choose it.
- The static catalog is in [`drawvoice/design_vocabulary.py`](../drawvoice/design_vocabulary.py). Only the short `DESIGN_PROMPT_HINT` excerpt is intended for the model's per-turn context. It has a fixed 384 UTF-8-byte cap; the complete request still has to pass the existing context budget. Do not append the whole glossary or fetch an external glossary at runtime.
- An ASR experiment could use a small offline subset as contextual hints. Do not enable that broadly or claim it improves real speech without a matched audio eval. Compare complete-label accuracy, false changes on nearby ordinary speech, the local model’s translation, and final-to-visible latency against the unmodified baseline. Keep typed or injected text checks separate from microphone results. Use synthetic speech or explicitly consented recordings.
- Regression examples: `Draw an API Gateway labeled box` should preserve the full label; `Draw a worker stack called Kafka Consumers` should be one labeled group only; `Connect Orders Service to Kafka Topic` should bind only those existing names in that order. An unrelated remark containing `Kafka`, an instruction with an ambiguous endpoint, or a request for a `gRPC`-labeled arrow should not silently produce an unrelated box or a downgraded arrow.

### References

- [Excalidraw scene JSON](https://plus.excalidraw.com/docs/sdk/codebase/json-schema) and [element types](https://github.com/excalidraw/excalidraw/blob/master/packages/element/src/types.ts) for the separation of scene elements, plus [arrow bindings](https://plus.excalidraw.com/docs/sdk/excalidraw/api/excalidraw-element-skeleton#arrow-bindings) and [arrow labels in diagrams](https://plus.excalidraw.com/use-cases/uml-diagram).
- [Apple Speech contextualStrings](https://developer.apple.com/documentation/speech/sfspeechrecognitionrequest/contextualstrings) for optional recognition hints.
- [AWS API Gateway concepts](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-basic-concept.html), [Elastic Load Balancing](https://docs.aws.amazon.com/elasticloadbalancing/latest/userguide/what-is-load-balancing.html), and [NGINX proxy documentation](https://nginx.org/en/docs/http/ngx_http_proxy_module.html) for traffic-entry terms.
- [PostgreSQL standby servers](https://www.postgresql.org/docs/current/warm-standby.html), [Kafka introduction](https://kafka.apache.org/intro/), and [RabbitMQ AMQP concepts](https://www.rabbitmq.com/tutorials/amqp-concepts) for storage and messaging distinctions.
- [HTTP semantics (RFC 9110)](https://www.rfc-editor.org/rfc/rfc9110), [gRPC overview](https://grpc.io/docs/what-is-grpc/introduction/), and [WebSocket (RFC 6455)](https://www.rfc-editor.org/rfc/rfc6455) for interface and protocol terminology.
