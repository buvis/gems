from __future__ import annotations

import os
from pathlib import Path

import pytest
from buvis.pybase.configuration.resolver import ConfigResolver
from fctracker.settings import FctrackerSettings


@pytest.fixture(autouse=True)
def _isolate(fctracker_env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # conftest sets BUVIS_FCTRACKER_* for every test; these tests need a clean env.
    for name in list(os.environ):
        if name.upper().startswith("BUVIS_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)


def test_nested_env_for_currency_code_keeps_yaml_symbol(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("local_currency: {code: EUR, symbol: E}\n")
    monkeypatch.setenv("BUVIS_FCTRACKER_LOCAL_CURRENCY__CODE", "USD")

    currency = ConfigResolver().resolve(FctrackerSettings, config_path=config).local_currency

    assert (currency.code, currency.symbol, currency.precision) == ("USD", "E", 2)


def test_nested_env_for_a_currency_keeps_the_yaml_key_spelling(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "config.yaml"
    config.write_text('foreign_currencies: {EUR: {symbol: "€", precision: 2}}\n')
    monkeypatch.setenv("BUVIS_FCTRACKER_FOREIGN_CURRENCIES__EUR__PRECISION", "0")

    currencies = ConfigResolver().resolve(FctrackerSettings, config_path=config).foreign_currencies

    assert list(currencies) == ["EUR"]
    assert (currencies["EUR"].symbol, currencies["EUR"].precision) == ("€", 0)
