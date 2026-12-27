from app.check import dollar_amounts, unsupported_amounts


def test_reads_common_ways_of_writing_money():
    text = "$1,400 now, $80 a month, $1.2 million, $297k"
    assert [v for _, v in dollar_amounts(text)] == [1400, 80, 1_200_000, 297_000]


def test_rounded_figure_passes_and_invented_one_is_named():
    assert unsupported_amounts("About $297k", [296_431]) == []
    assert unsupported_amounts("You'd have $500,000", [296_431]) == ["$500,000"]
