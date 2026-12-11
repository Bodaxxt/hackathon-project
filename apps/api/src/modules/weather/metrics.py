from prometheus_client import Counter, Gauge, Histogram

weather_fetch_total = Counter(
    "weather_fetch_total",
    "Total upstream weather fetch attempts by provider and status",
    ["provider", "status"],
)

weather_fetch_duration_seconds = Histogram(
    "weather_fetch_duration_seconds",
    "Duration of upstream weather fetch requests in seconds",
    ["provider"],
)

weather_snapshots_valid_total = Counter(
    "weather_snapshots_valid_total",
    "Total valid normalized weather snapshot rows persisted",
)

weather_circuit_open = Gauge(
    "weather_circuit_open",
    "Whether the circuit breaker is open (1) or closed (0) per provider",
    ["provider"],
)
