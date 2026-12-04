from __future__ import annotations

import unittest
from array import array

from janome.tokenizer import Tokenizer

from god_bot import generator, persona
from god_bot.tokenizer import TOKENIZER, compact_tokenizer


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
