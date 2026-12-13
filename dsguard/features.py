"""Registry of engineered features the feature-engineer agent may choose from.

Every transform here is row-wise and stateless: a row's output depends only on that
row, never on other rows, column statistics or the target. That makes them safe to
run anywhere, and they still run inside the sklearn Pipeline (as the first step) so
the fitted model is one self-contained object.

Anything that does need statistics (imputation, scaling, encoding) is fitted inside
the Pipeline's ColumnTransformer, so it only ever learns from the training fold.

To add a feature: write a row-wise function, register it with its inputs and output
kinds, and add a case to tests/test_features.py proving it is row-wise.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

_TITLE_MAP = {"Mr": "Mr", "Mrs": "Mrs", "Miss": "Miss", "Master": "Master", "Ms": "Miss",
              "Mlle": "Miss", "Mme": "Mrs", "Dr": "Officer/Prof", "Rev": "Officer/Prof",
              "Col": "Officer/Prof", "Major": "Officer/Prof", "Capt": "Officer/Prof",
              "Lady": "Noble", "Countess": "Noble", "the Countess": "Noble", "Sir": "Noble",
              "Don": "Noble", "Dona": "Noble", "Jonkheer": "Noble"}


def title_from_name(df):
    raw = df["name"].astype(str).str.extract(r",\s*([^.]+)\.")[0].str.strip()
    df["title"] = raw.map(_TITLE_MAP).fillna("Other")
    return df


def family_size(df):
    df["family_size"] = df["sibsp"].fillna(0) + df["parch"].fillna(0) + 1
    return df


def is_alone(df):
    df["is_alone"] = ((df["sibsp"].fillna(0) + df["parch"].fillna(0)) == 0).astype(int)
    return df


def deck_from_cabin(df):
    df["deck"] = df["cabin"].astype("object").where(df["cabin"].notna(), "U").astype(str).str[0]
    return df


def cabin_known(df):
    df["cabin_known"] = df["cabin"].notna().astype(int)
    return df


def log_fare(df):
    df["log_fare"] = np.log1p(df["fare"].clip(lower=0))
    return df


def capital_net(df):
    df["capital_net"] = df["capital-gain"].fillna(0) - df["capital-loss"].fillna(0)
    return df


def has_capital_gain(df):
    df["has_capital_gain"] = (df["capital-gain"].fillna(0) > 0).astype(int)
    return df


def has_capital_loss(df):
    df["has_capital_loss"] = (df["capital-loss"].fillna(0) > 0).astype(int)
    return df


@dataclass(frozen=True)
class Feature:
    fn: Callable
    inputs: tuple
    outputs: dict          # output column -> "numeric" | "categorical"
    description: str


REGISTRY: dict[str, Feature] = {
    "title_from_name": Feature(title_from_name, ("name",), {"title": "categorical"},
                               "Honorific parsed from the name (Mr, Mrs, Miss, Master, rare titles grouped)."),
    "family_size": Feature(family_size, ("sibsp", "parch"), {"family_size": "numeric"},
                           "sibsp + parch + 1."),
    "is_alone": Feature(is_alone, ("sibsp", "parch"), {"is_alone": "numeric"},
                        "1 when travelling with no siblings, spouse, parents or children."),
    "deck_from_cabin": Feature(deck_from_cabin, ("cabin",), {"deck": "categorical"},
                               "First letter of the cabin, 'U' when unknown."),
    "cabin_known": Feature(cabin_known, ("cabin",), {"cabin_known": "numeric"},
                           "1 when a cabin number is recorded."),
    "log_fare": Feature(log_fare, ("fare",), {"log_fare": "numeric"}, "log(1 + fare)."),
    "capital_net": Feature(capital_net, ("capital-gain", "capital-loss"), {"capital_net": "numeric"},
                           "capital-gain minus capital-loss."),
    "has_capital_gain": Feature(has_capital_gain, ("capital-gain",), {"has_capital_gain": "numeric"},
                                "1 when capital-gain > 0."),
    "has_capital_loss": Feature(has_capital_loss, ("capital-loss",), {"has_capital_loss": "numeric"},
                                "1 when capital-loss > 0."),
}


def add_engineered(df: pd.DataFrame, names=()) -> pd.DataFrame:
    """Pipeline step 1. Module-level so a fitted Pipeline can be pickled."""
    df = df.copy()
    for n in names:
        df = REGISTRY[n].fn(df)
    return df
