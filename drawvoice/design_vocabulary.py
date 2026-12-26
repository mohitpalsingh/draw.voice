"""Optional recognition context for common systems diagrams, never drawing authority.

The glossary does not map transcripts to commands, resolve aliases, or supply
labels. ASR integrations may bias recognition with a small selected subset;
the original finalized text still goes to Gemma verbatim.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Cue:
    group: str
    terms: tuple[str, ...]


ENTITY_CUES = (
    Cue("clients", ("client", "web client", "mobile client", "browser", "API client")),
    Cue("traffic", ("DNS", "CDN", "load balancer", "API gateway", "reverse proxy", "ingress")),
    Cue("compute", ("API service", "backend service", "worker", "worker pool", "scheduler", "pod")),
    Cue("storage", ("cache", "Redis", "database", "DB", "PostgreSQL", "primary database",
                    "read replica", "shard", "object storage")),
    Cue("messaging", ("Kafka", "topic", "partition", "broker", "producer", "consumer",
                      "consumer group", "consumer worker", "RabbitMQ", "queue", "exchange",
                      "binding", "dead letter queue")),
    Cue("boundaries", ("region", "availability zone", "VPC", "cluster")),
    Cue("operations", ("metrics", "logs", "traces", "collector", "monitoring")),
)

ARROW_CUES = (
    Cue("requests", ("calls", "routes to", "forwards to", "sends a request to")),
    Cue("data access", ("reads from", "writes to", "reads and writes", "invalidates")),
    Cue("events", ("publishes to", "subscribes to", "consumes from", "acknowledges")),
    Cue("copies", ("replicates to", "pulls from", "copies to", "backs up to")),
    Cue("protocol and interface terms", ("HTTP", "HTTPS", "gRPC", "RPC", "REST", "TCP",
                                         "WebSocket", "AMQP")),
)

# Recognition cues only. The left and right forms are NOT interchangeable board
# names or trusted entity identities. Some spellings can be legitimate labels.
SPOKEN_VARIANTS = (
    ("API", ("A P I",)),
    ("CDN", ("C D N",)),
    ("DB", ("D B", "dee bee")),
    ("DNS", ("D N S",)),
    ("gRPC", ("G R P C", "gee ar pee see")),
    ("HTTP", ("H T T P",)),
    ("HTTPS", ("H T T P S",)),
    ("Kafka", ("Kaf ka",)),
    ("PostgreSQL", ("Postgres", "Postgre S Q L")),
    ("RabbitMQ", ("Rabbit M Q",)),
    ("Redis", ("Red iss",)),
    ("VPC", ("V P C",)),
)

# This small, constant excerpt is the only part intended for the per-turn
# translator prompt. Check the byte cap, not a tokenizer-specific estimate.
DESIGN_HINT_MAX_BYTES = 384
DESIGN_PROMPT_HINT = (
    "Diagram names may include API Gateway, load balancer, reverse proxy, client, "
    "worker pool, Redis, database, read replica, Kafka topic or consumer group. "
    "These are recognition hints, not aliases or extra instructions. Copy names "
    "verbatim. Read/write, publish/subscribe, replication and HTTP/gRPC never "
    "imply extra objects, a protocol label, or arrow direction."
)
