from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from god_bot.corpus import (
    MemoryMessage,
    SeedCorpus,
    load_seed_corpus,
    tail_keys,
)
from god_bot.generator import ReudyEngine


class SeedCorpusTests(unittest.TestCase):
    def test_messages_keep_list_numbering(self) -> None:
        corpus = SeedCorpus([(7, "おはよう"), (7, "元気だよ"), (8, "またね")])
        self.assertEqual(len(corpus), 3)
        self.assertEqual(
            list(corpus),
            [
                MemoryMessage(-1, 0, "おはよう", 7),
                MemoryMessage(-2, 1, "元気だよ", 7),
                MemoryMessage(-3, 0, "またね", 8),
            ],
        )
        self.assertEqual(corpus[-1].content, "またね")
        self.assertEqual(
            [message.content for message in corpus[1:]],
            ["元気だよ", "またね"],
        )
        self.assertEqual(corpus.content_length(1), 4)
        with self.assertRaises(IndexError):
            corpus[3]

    def test_empty_corpus(self) -> None:
        corpus = load_seed_corpus(None)
        self.assertEqual(len(corpus), 0)
        self.assertEqual(corpus.tail_matches({"ですね"}), set())
        self.assertEqual(corpus.indices_containing("猫"), [])

    def test_loads_file_without_comments_or_blank_lines(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "corpus.txt"
            path.write_text(
                "# comment\n3\t猫が好き\n\nIDなしの行\n-4\t 犬も好き \n",
                encoding="utf-8",
            )
            corpus = load_seed_corpus(path)
        self.assertEqual(
            [(m.conversation_id, m.content) for m in corpus],
            [(3, "猫が好き"), (0, "IDなしの行"), (-4, "犬も好き")],
        )

    def test_large_conversation_ids_survive(self) -> None:
        corpus = SeedCorpus([(2**40, "大きなID"), (-(2**40), "負のID")])
        self.assertEqual(
            [message.conversation_id for message in corpus],
            [2**40, -(2**40)],
        )

    def test_tail_matches_agree_with_tail_keys(self) -> None:
        contents = [
            "Rubyってどうよ？",
            "今日は暑いですね",
            "そうなんですか",
            "カレー食べたい",
            "😀絵文字も平気だよね",
            "xyz",
        ]
        corpus = SeedCorpus((0, content) for content in contents)
        for query in ("Railsってどうよ？", "寒いですね", "眠たい", "abc"):
            keys = tail_keys(query)
            expected = {
                index
                for index, content in enumerate(contents)
                if tail_keys(content) & keys
            }
            self.assertEqual(corpus.tail_matches(keys), expected, query)

    def test_indices_containing_ignores_matches_across_messages(self) -> None:
        contents = ["今日は晴", "れのち曇り", "", "晴れの日", "晴れ晴れ"]
        corpus = SeedCorpus((0, content) for content in contents)
        for word in ("晴れ", "曇り", "の", "雪", "今日は晴れ"):
            self.assertEqual(
                corpus.indices_containing(word),
                [
                    index
                    for index, content in enumerate(contents)
                    if word in content
                ],
                word,
            )

    def test_engine_reads_seed_and_dynamic_memory_as_one_list(self) -> None:
        seed = SeedCorpus(
            [(1, "Rubyってどうよ？"), (1, "Rubyは最高だよ！")]
        )
        engine = ReudyEngine(
            seed_messages=seed,
            seed_corpus_weight=1.0,
            recent_unused_messages=0,
            response_drift_rate=0,
            word_splice_rate=0,
            word_mutation_rate=0,
            rng=random.Random(1),
        )
        reply = engine.respond(
            "Railsってどうよ？",
            [MemoryMessage(10, 5, "関係ない話", conversation_id=-1)],
        )
        assert reply is not None
        self.assertEqual(reply.text, "Rubyは最高だよ！")
        self.assertEqual(reply.base_message_id, -2)

    def test_random_fallback_skips_unusable_seed_messages(self) -> None:
        seed = SeedCorpus(
            [(0, "長すぎて返事には使えない初期コーパスの発話です")] * 200
            + [(0, "短い返事")]
        )
        engine = ReudyEngine(
            seed_messages=seed,
            recent_unused_messages=0,
            max_reply_source_length=10,
            word_splice_rate=0,
            word_mutation_rate=0,
            rng=random.Random(3),
        )
        reply = engine.respond("xyz", [])
        assert reply is not None
        self.assertEqual(reply.text, "短い返事")

    def test_oracle_quote_finds_the_one_single_line_seed(self) -> None:
        seed = SeedCorpus([(0, "二行の\n発話")] * 200 + [(0, "唯一の名言")])
        for rng_seed in range(20):
            engine = ReudyEngine(
                seed_messages=seed,
                rng=random.Random(rng_seed),
            )
            self.assertIn("「唯一の名言」", engine.oracle_quote([]))


if __name__ == "__main__":
    unittest.main()
