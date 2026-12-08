from docuchat.text import text_of


def test_plain_string_is_returned_stripped():
    assert text_of("  olá  ") == "olá"


def test_gemini_blocks_keep_only_the_text():
    blocks = [{"type": "text", "text": "Treina pernas.", "extras": {"signature": "EqMBCq..."}}]
    assert text_of(blocks) == "Treina pernas."


def test_mixed_blocks_join_text_and_skip_non_text():
    blocks = ["A ", {"type": "text", "text": "B"}, {"type": "thinking", "thinking": "segredo"}, {"type": "text", "text": " C"}]
    assert text_of(blocks) == "A B C"


def test_empty_and_none():
    assert text_of(None) == "" and text_of([]) == ""
