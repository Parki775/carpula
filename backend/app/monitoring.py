"""Prometheus metrics, served at /metrics for the Grafana dashboard (devops/grafana)."""

from prometheus_client import Counter, Histogram

agent_calls = Counter("carpula_agent_calls_total", "Agent calls by harness outcome", ["status"])
agent_tasks = Counter("carpula_agent_task_total", "Agent calls by task and harness outcome", ["task", "status"])
agent_latency = Histogram(
    "carpula_agent_latency_seconds", "Time spent in the harness per agent task",
    buckets=(0.25, 0.5, 1, 2, 3, 5, 8, 13, 20, 40, 90),
)
price_flow = Counter("carpula_price_flow_total", "Price flow runs by outcome", ["outcome"])
criteria = Counter("carpula_criteria_total", "Eval criteria checked in production", ["criterion", "result"])
verdicts = Counter("carpula_verdict_total", "Verdicts shown to riders, by label", ["label"])
fuel_checks = Counter("fuel_check_total", "Fuel price agent runs by result", ["result"])
http_requests = Counter("carpula_http_requests_total", "API responses by status class (KPI: error rate)", ["code_class"])
