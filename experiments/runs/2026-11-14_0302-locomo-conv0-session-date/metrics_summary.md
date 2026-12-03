# Metrics

- answerer model: `gpt-5`; memory-token encoding: `o200k_base`
- per-question cutoff: **200** (largest cutoff the answerer ran at)
- wrote `per_question_metrics.csv` (152 rows), `per_session_metrics.csv` (419 rows)
- judge cost is intentionally **not** measured.

## Per-question latency & tokens (overall)
### all questions
- search_latency_ms: n=152, mean=624.87, p50=573.3, p95=930.05
- answer_latency_ms: n=152, mean=9514.05, p50=8105.19, p95=18831.25
- total_latency_ms: n=152, mean=10138.92, p50=8672.8, p95=19397.47
- memory_tokens: n=152, mean=6716.93, p50=6688.0, p95=7294.4

## Per-question by category
### multi-hop
- search_latency_ms: n=32, mean=616.51, p50=559.0, p95=807.34
- answer_latency_ms: n=32, mean=12832.58, p50=11445.5, p95=25126.64
- total_latency_ms: n=32, mean=13449.09, p50=12135.75, p95=25683.42
- memory_tokens: n=32, mean=6671.12, p50=6570.5, p95=7281.85

### open-domain
- search_latency_ms: n=13, mean=624.26, p50=581.3, p95=875.0
- answer_latency_ms: n=13, mean=10698.86, p50=10885.47, p95=14669.37
- total_latency_ms: n=13, mean=11323.12, p50=11466.77, p95=15222.71
- memory_tokens: n=13, mean=6645.23, p50=6646.0, p95=6985.0

### single-hop
- search_latency_ms: n=70, mean=639.26, p50=563.45, p95=1083.44
- answer_latency_ms: n=70, mean=8728.33, p50=7758.59, p95=17180.77
- total_latency_ms: n=70, mean=9367.59, p50=8353.18, p95=17811.07
- memory_tokens: n=70, mean=6674.31, p50=6643.5, p95=7264.05

### temporal
- search_latency_ms: n=37, mean=605.11, p50=593.4, p95=755.22
- answer_latency_ms: n=37, mean=7714.17, p50=6988.49, p95=11161.3
- total_latency_ms: n=37, mean=8319.28, p50=7712.59, p95=11709.54
- memory_tokens: n=37, mean=6862.35, p50=6869.0, p95=7370.0

## Memory building (conversation totals)
- add requests: 419; memories stored: 771
- total extraction tokens: prompt=3540698, completion=39787, total=3580485
- total add time (client): 1443558.4 ms over 419 measured add(s)
