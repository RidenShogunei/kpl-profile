"""Guardrail test: reject zero-sum share metrics in context/process modeling."""

import pytest

from kpl_profile.models.player_process import (
    ALLOWED_PROCESS_METRICS,
    FORBIDDEN_ZERO_SUM_METRICS,
    validate_context_metrics,
)


def test_allowed_metrics_pass() -> None:
    validate_context_metrics(ALLOWED_PROCESS_METRICS)


@pytest.mark.parametrize("bad_metric", FORBIDDEN_ZERO_SUM_METRICS)
def test_zero_sum_metrics_rejected(bad_metric: str) -> None:
    with pytest.raises(ValueError, match="Zero-sum"):
        validate_context_metrics(["participation_rate", bad_metric])
