"""Guardrail test: player process model must NOT include contemporaneous in-game pace variables."""

import pytest

from kpl_profile.models.player_process import FORBIDDEN_BAD_CONTROLS, validate_process_controls


def test_predetermined_controls_pass() -> None:
    validate_process_controls(["dur_sec", "pace_prior_dur", "pace_prior_kpm", "opp_theta_oof"])


@pytest.mark.parametrize("bad_ctrl", FORBIDDEN_BAD_CONTROLS)
def test_contemporaneous_pace_rejected(bad_ctrl: str) -> None:
    with pytest.raises(ValueError, match="bad controls"):
        validate_process_controls(["dur_sec", bad_ctrl])
