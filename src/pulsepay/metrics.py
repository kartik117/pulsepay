from prometheus_client import Counter, Histogram

payments_received_total = Counter(
    "pulsepay_payments_received_total", "Payments accepted by the gateway", ["merchant_id"]
)
payments_processed_total = Counter(
    "pulsepay_payments_processed_total", "Payments processed by terminal status", ["status"]
)
fraud_checks_total = Counter(
    "pulsepay_fraud_checks_total", "Fraud checks performed", ["outcome"]
)
circuit_breaker_state_changes_total = Counter(
    "pulsepay_circuit_breaker_state_changes_total", "Circuit breaker state transitions", ["new_state"]
)
payment_processing_duration_seconds = Histogram(
    "pulsepay_payment_processing_duration_seconds", "Time from requested to terminal status"
)
