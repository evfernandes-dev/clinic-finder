import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import deduplicate as dd


def make_record(**overrides):
    record = {column: "" for column in dd.STANDARD_COLUMNS}
    record.update(overrides)
    return record


class DedupRegressionTests(unittest.TestCase):
    def test_merge_prefers_exact_match_over_earlier_suspected_match(self):
        original = make_record(
            nome_clinica="Clínica Alfa", cidade="Recife", endereco="Rua A, 1"
        )
        branch = dict(original, endereco="Rua B, 2")
        repeated = dict(branch, nome_clinica="CLINICA ALFA")

        accepted, exact, suspected = dd.split_new_records(
            [original], [branch, repeated]
        )

        self.assertEqual(accepted, [branch])
        self.assertEqual([item["index"] for item in suspected], [0])
        self.assertEqual([item["index"] for item in exact], [1])
        self.assertEqual(exact[0]["duplicate_of"], 1)
        self.assertEqual(exact[0]["origem"], "novo")

    def test_different_names_same_phone_and_address_are_suspected(self):
        first = make_record(
            nome_clinica="Clínica Alfa",
            cidade="Recife",
            endereco="Rua A, 1",
            telefone="(81) 3333-4444",
        )
        second = make_record(
            nome_clinica="Clínica Beta",
            cidade="Recife",
            endereco="Rua A, 1",
            telefone="(81) 3333-4444",
        )

        outcome = dd.deduplicate_records([first, second])

        self.assertEqual(len(outcome.unique), 2)
        self.assertEqual(len(outcome.exact_duplicates), 0)
        self.assertEqual(len(outcome.suspected_duplicates), 1)

    def test_house_number_suffix_is_not_the_same_address(self):
        first = make_record(
            nome_clinica="Clínica Alfa",
            cidade="Recife",
            endereco="Avenida Boa Viagem, 500",
            telefone="(81) 3333-4444",
        )
        second = make_record(
            nome_clinica="Clínica Alfa",
            cidade="Recife",
            endereco="Avenida Boa Viagem, 5000",
            telefone="(81) 3333-4444",
        )

        outcome = dd.deduplicate_records([first, second])

        self.assertEqual(len(outcome.unique), 2)
        self.assertEqual(len(outcome.exact_duplicates), 0)
        self.assertEqual(len(outcome.suspected_duplicates), 1)

    def test_same_name_and_phone_with_conflicting_addresses_is_suspected(self):
        first = make_record(
            nome_clinica="Clínica Alfa",
            cidade="Recife",
            endereco="Rua A, 1",
            telefone="(81) 3333-4444",
        )
        second = make_record(
            nome_clinica="Clínica Alfa",
            cidade="Recife",
            endereco="Rua B, 2",
            telefone="(81) 3333-4444",
        )

        outcome = dd.deduplicate_records([first, second])

        self.assertEqual(len(outcome.unique), 2)
        self.assertEqual(len(outcome.exact_duplicates), 0)
        self.assertEqual(len(outcome.suspected_duplicates), 1)

    def test_same_name_phone_and_source_without_address_is_exact(self):
        first = make_record(
            nome_clinica="Clínica Alfa",
            telefone="(81) 3333-4444",
            url_fonte="https://fonte.example/alfa",
        )
        second = make_record(
            nome_clinica="Clínica Alfa",
            telefone="(81) 3333-4444",
            url_fonte="https://fonte.example/alfa",
        )

        outcome = dd.deduplicate_records([first, second])

        self.assertEqual(len(outcome.unique), 1)
        self.assertEqual(len(outcome.exact_duplicates), 1)

    def test_same_name_and_phone_without_address_different_source_is_suspected(
        self,
    ):
        first = make_record(
            nome_clinica="Clínica Alfa",
            telefone="(81) 3333-4444",
            url_fonte="https://fonte.example/alfa",
        )
        second = make_record(
            nome_clinica="Clínica Alfa",
            telefone="(81) 3333-4444",
            url_fonte="https://fonte.example/beta",
        )

        outcome = dd.deduplicate_records([first, second])

        self.assertEqual(len(outcome.unique), 2)
        self.assertEqual(len(outcome.exact_duplicates), 0)
        self.assertEqual(len(outcome.suspected_duplicates), 1)
        self.assertIn(
            "fonte", outcome.suspected_duplicates[0]["motivo"]
        )

    def test_old_row_without_address_and_same_source_is_exact(self):
        old = make_record(
            nome_clinica="Clínica Alfa",
            telefone="(81) 3333-4444",
            url_fonte="https://fonte.example/alfa",
        )
        new = make_record(
            nome_clinica="Clínica Alfa",
            telefone="(81) 3333-4444",
            endereco="Rua B, 2",
            url_fonte="https://fonte.example/alfa",
        )

        outcome = dd.deduplicate_records([old, new])

        self.assertEqual(len(outcome.unique), 1)
        self.assertEqual(len(outcome.exact_duplicates), 1)

    def test_old_row_without_address_and_different_source_is_suspected(self):
        old = make_record(
            nome_clinica="Clínica Alfa",
            telefone="(81) 3333-4444",
            url_fonte="https://fonte.example/alfa",
        )
        new = make_record(
            nome_clinica="Clínica Alfa",
            telefone="(81) 3333-4444",
            endereco="Rua B, 2",
            url_fonte="https://fonte.example/beta",
        )

        outcome = dd.deduplicate_records([old, new])

        self.assertEqual(len(outcome.unique), 2)
        self.assertEqual(len(outcome.exact_duplicates), 0)
        self.assertEqual(len(outcome.suspected_duplicates), 1)

    def test_same_name_and_address_is_still_exact(self):
        first = make_record(
            nome_clinica="Clínica Alfa",
            cidade="Recife",
            endereco="Rua A, 1",
            telefone="(81) 3333-4444",
        )
        second = make_record(
            nome_clinica="Clínica Alfa",
            cidade="Recife",
            endereco="Rua A, 1",
            telefone="(81) 4444-5555",
        )

        outcome = dd.deduplicate_records([first, second])

        self.assertEqual(len(outcome.unique), 1)
        self.assertEqual(len(outcome.exact_duplicates), 1)

    def test_address_match_requires_a_token_boundary(self):
        self.assertFalse(
            dd._addresses_match(
                "avenida boa viagem 500",
                "avenida boa viagem 5000",
                "recife",
                "recife",
            )
        )
        self.assertTrue(
            dd._addresses_match(
                "avenida boa viagem 500",
                "avenida boa viagem 500 loja 2",
                "recife",
                "recife",
            )
        )


if __name__ == "__main__":
    unittest.main()
