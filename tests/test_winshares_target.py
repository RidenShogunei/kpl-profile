"""Guardrail test: win-shares regression must NOT target gold_diff_per_min."""

import pandas as pd
import pytest

from kpl_profile.models.player_process import fit_winshares_weights


def test_winshares_rejects_gold_diff_per_min_target() -> None:
    dummy = pd.DataFrame({"battle_id": ["b1"], "gold_diff_per_min": [100.0], "camp1_win": [1]})
    with pytest.raises(ValueError, match="Circularity guard"):
        fit_winshares_weights(dummy, dummy, dummy, target_col="gold_diff_per_min")
