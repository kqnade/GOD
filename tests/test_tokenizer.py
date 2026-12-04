from __future__ import annotations

import unittest
from array import array

from janome.tokenizer import Tokenizer

from god_bot import generator, persona
from god_bot.tokenizer import TOKENIZER, compact_tokenizer

# What Janome 0.5.0 returns before its tables are packed, recorded from a
# process that never imported god_bot.tokenizer.
UNPACKED_JANOME_TOKENS = {
    "今日は揖保乃糸を食べたいですね": [
        ("今日", "名詞,副詞可能,*,*", "今日"),
        ("は", "助詞,係助詞,*,*", "は"),
        ("揖保", "名詞,固有名詞,人名,姓", "揖保"),
        ("乃糸", "名詞,一般,*,*", "乃糸"),
        ("を", "助詞,格助詞,一般,*", "を"),
        ("食べ", "動詞,自立,*,*", "食べる"),
        ("たい", "助動詞,*,*,*", "たい"),
        ("です", "助動詞,*,*,*", "です"),
        ("ね", "助詞,終助詞,*,*", "ね"),
    ],
    "猫がソファで眠っていて、とても可愛かった。": [
        ("猫", "名詞,一般,*,*", "猫"),
        ("が", "助詞,格助詞,一般,*", "が"),
        ("ソファ", "名詞,一般,*,*", "ソファ"),
        ("で", "助詞,格助詞,一般,*", "で"),
        ("眠っ", "動詞,自立,*,*", "眠る"),
        ("て", "助詞,接続助詞,*,*", "て"),
        ("い", "動詞,非自立,*,*", "いる"),
        ("て", "助詞,接続助詞,*,*", "て"),
        ("、", "記号,読点,*,*", "、"),
        ("とても", "副詞,助詞類接続,*,*", "とても"),
        ("可愛かっ", "形容詞,自立,*,*", "可愛い"),
        ("た", "助動詞,*,*,*", "た"),
        ("。", "記号,句点,*,*", "。"),
    ],
    "😀 絵文字と unknown ワード": [
        ("😀", "記号,一般,*,*", "😀"),
        (" ", "記号,空白,*,*", " "),
        ("絵文字", "名詞,一般,*,*", "絵文字"),
        ("と", "助詞,並立助詞,*,*", "と"),
        (" ", "記号,空白,*,*", " "),
        ("unknown", "名詞,固有名詞,組織,*", "unknown"),
        (" ", "記号,空白,*,*", " "),
        ("ワード", "名詞,一般,*,*", "ワード"),
    ],
}


class TokenizerTests(unittest.TestCase):
    def test_modules_share_one_tokenizer(self) -> None:
        self.assertIs(generator._TOKENIZER, TOKENIZER)
        self.assertIs(persona._TOKENIZER, TOKENIZER)

    def test_janome_tables_are_packed(self) -> None:
        # Fails if a Janome upgrade moves the tables this module packs.
        dictionary = TOKENIZER.sys_dic
        self.assertTrue(
            all(isinstance(row, array) for row in dictionary.connections)
        )
        for store in (dictionary.entries_compact, dictionary.entries_extra):
            for _, index in store.values():
                self.assertIsInstance(index["positions"], array)
        self.assertTrue(compact_tokenizer(TOKENIZER))

    def test_packing_does_not_change_tokens(self) -> None:
        for text, expected in UNPACKED_JANOME_TOKENS.items():
            self.assertEqual(
                [
                    (token.surface, token.part_of_speech, token.base_form)
                    for token in TOKENIZER.tokenize(text)
                ],
                expected,
                text,
            )

    def test_new_tokenizer_still_works_after_packing(self) -> None:
        # Packing deletes the FST's base64 source, which Tokenizer() reads.
        fresh = Tokenizer()
        for text in (
            "今日は揖保乃糸を食べたいですね",
            "Visual Studio Codeで攻殻機動隊を見る",
            "😀 絵文字と unknown ワード",
        ):
            self.assertEqual(
                [
                    (token.surface, token.part_of_speech, token.base_form)
                    for token in TOKENIZER.tokenize(text)
                ],
                [
                    (token.surface, token.part_of_speech, token.base_form)
                    for token in fresh.tokenize(text)
                ],
            )


if __name__ == "__main__":
    unittest.main()
