"""Tests de cohérence des définitions de cartes et de dashboards Metabase."""

from src.bi.catalog import build_cards, build_dashboards
from src.bi.specs import GRID_COLUMNS


def test_dashboard_cards_are_all_defined() -> None:
    cards = {card.key for card in build_cards()}
    for dashboard in build_dashboards():
        for card_key, *_ in dashboard.layout:
            assert card_key in cards


def test_template_tags_are_declared_in_sql() -> None:
    for card in build_cards():
        for tag in card.template_tags:
            assert "{{" + tag.name + "}}" in card.sql


def test_sales_dashboard_filters_are_mapped_on_filtered_cards() -> None:
    cards = {card.key: card for card in build_cards()}
    ventes = next(d for d in build_dashboards() if d.key == "ventes")

    assert set(ventes.filters) == {"periode", "canal"}
    for card_key, *_ in ventes.layout:
        tags = {tag.name for tag in cards[card_key].template_tags}
        if tags & {"periode", "canal"}:
            assert tags == {"periode", "canal"}


def test_layout_fits_the_grid() -> None:
    for dashboard in build_dashboards():
        for card_key, row, col, size_x, size_y in dashboard.layout:
            assert row >= 0, card_key
            assert col >= 0, card_key
            assert size_x > 0 and size_y > 0, card_key
            assert col + size_x <= GRID_COLUMNS, (dashboard.key, card_key)


def test_filter_value_cards_exist() -> None:
    keys = {card.key for card in build_cards()}
    assert {"filter_periodes", "filter_canaux"} <= keys
