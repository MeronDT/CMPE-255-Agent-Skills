"""Every registered feature must be row-wise: a row's output cannot depend on other rows."""
import pandas as pd
import pytest

from dsguard.common import ROOT
from dsguard.features import REGISTRY, add_engineered

DATA = {"titanic": pd.read_csv(ROOT / "data/raw/titanic.csv").head(300),
        "adult": pd.read_csv(ROOT / "data/raw/adult.csv").head(300)}


def _frame_for(feature):
    for df in DATA.values():
        if set(REGISTRY[feature].inputs) <= set(df.columns):
            return df
    raise AssertionError(f"no sample data has the inputs of {feature}")


@pytest.mark.parametrize("feature", sorted(REGISTRY))
def test_feature_is_row_wise(feature):
    df = _frame_for(feature)
    outs = list(REGISTRY[feature].outputs)
    batch = add_engineered(df, [feature])[outs].reset_index(drop=True)
    one_by_one = pd.concat([add_engineered(df.iloc[[i]], [feature])[outs] for i in range(len(df))]).reset_index(drop=True)
    pd.testing.assert_frame_equal(batch, one_by_one, check_dtype=False)
    shuffled = add_engineered(df.sample(frac=1, random_state=1), [feature])[outs].sort_index().reset_index(drop=True)
    pd.testing.assert_frame_equal(batch, shuffled, check_dtype=False)


@pytest.mark.parametrize("feature", sorted(REGISTRY))
def test_feature_never_reads_the_target(feature):
    assert not {"survived", "class"} & set(REGISTRY[feature].inputs)
