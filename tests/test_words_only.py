"""words_only on a watchlist entry: the board is read by its search_words alone, never asked for as a whole. On made-up
boards."""

import dataclasses

import pytest

from jobwatch import config, filters, watch

from .test_search_words import BIG, BOARD, board, old, opened  # noqa: F401


def test_words_only_reads_by_the_words_alone(opened):  # noqa: F811
    cfg, _ = opened(["robotics", "compiler"], title=r"\bengineer\b")
    only = dataclasses.replace(cfg.boards[0], words_only=True)
    assert filters.board_reads(only, cfg.filters_of(only))["search"] == ["robotics", "compiler"]
    assert filters.board_reads(cfg.boards[0], cfg.filters_of(cfg.boards[0]))["search"] == ["", "robotics", "compiler"]


def test_a_words_only_check_skips_the_clerks_and_closes_nothing(opened, tmp_path):  # noqa: F811
    cfg, store = opened(["robotics", "compiler"])
    path = cfg.path
    path.write_text(path.read_text().replace("search_words: [robotics, compiler]",
                                             "search_words: [robotics, compiler], words_only: true"))
    cfg = config.load(path)
    assert cfg.boards[0].words_only
    store.sync("workday", BOARD, [old()])
    got = watch.fetch_all(cfg, store, get=board(BIG))
    titles = {j.title for j, _ in store.jobs()}
    assert {"Robotics Engineer", "Compiler Engineer"} <= titles
    assert got.jobs == 3 and not any("Clerk" in t for t in titles)
    assert store.find(old().key)[1]["closed"] is None  # a read by words never marks a role gone


def test_words_only_survives_a_save_and_needs_words(tmp_path):
    path = tmp_path / "w.yaml"
    path.write_text("companies:\n  - {source: workday, board: initech.wd5/External, search_words: [robotics], "
                    "words_only: true}\n")
    cfg = config.set_search_words(path, "workday:initech.wd5/External", ["robotics", "compilers"])
    assert cfg.boards[0].words_only
    path.write_text("companies:\n  - {source: workday, board: initech.wd5/External, words_only: true}\n")
    with pytest.raises(config.ConfigError, match="words_only needs search_words"):
        config.load(path)
