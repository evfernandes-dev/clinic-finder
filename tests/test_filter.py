import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import deduplicate as dd
import locate as lc
import process_csv as pc


def make_record(**overrides):
    record = {column: "" for column in dd.STANDARD_COLUMNS}
    record.update(overrides)
    return record


def write_json(path, records):
    path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")


class ParseLocationTests(unittest.TestCase):
    def test_city_only(self):
        spec = lc.parse_location("Recife")
        self.assertEqual(spec.city, "Recife")
        self.assertEqual(spec.state, "")
        self.assertEqual(spec.country, "")

    def test_city_and_uf(self):
        spec = lc.parse_location("Recife, PE")
        self.assertEqual(spec.city, "Recife")
        self.assertEqual(spec.state, "PE")
        self.assertEqual(spec.country, "")

    def test_uf_is_not_a_country(self):
        spec = lc.parse_location("Recife, PE")
        self.assertNotEqual(spec.country, "Peru")

    def test_city_state_country(self):
        spec = lc.parse_location("Recife, Pernambuco, Brasil")
        self.assertEqual(spec.city, "Recife")
        self.assertEqual(spec.state, "Pernambuco")
        self.assertEqual(spec.country, "Brasil")

    def test_neighborhood_city_state_country(self):
        spec = lc.parse_location("Boa Viagem, Recife, PE, Brasil")
        self.assertEqual(spec.neighborhood, "Boa Viagem")
        self.assertEqual(spec.city, "Recife")
        self.assertEqual(spec.state, "PE")
        self.assertEqual(spec.country, "Brasil")

    def test_neighborhood_and_city_without_country(self):
        spec = lc.parse_location("Boa Viagem, Recife")
        self.assertEqual(spec.neighborhood, "Boa Viagem")
        self.assertEqual(spec.city, "Recife")

    def test_us_state(self):
        spec = lc.parse_location("New York, NY")
        self.assertEqual(spec.city, "New York")
        self.assertEqual(spec.state, "NY")

    def test_state_only(self):
        spec = lc.parse_location("Pernambuco")
        self.assertEqual(spec.state, "Pernambuco")
        self.assertEqual(spec.city, "")

    def test_country_only(self):
        spec = lc.parse_location("Brasil")
        self.assertEqual(spec.country, "Brasil")
        self.assertEqual(spec.city, "")

    def test_empty_location(self):
        self.assertFalse(lc.parse_location("").has_target)
        self.assertFalse(lc.parse_location(None).has_target)


class ClassifyTests(unittest.TestCase):
    def setUp(self):
        self.recife = lc.LocationSpec(city="Recife", state="PE", country="Brasil")
        self.boa_viagem = lc.LocationSpec(
            neighborhood="Boa Viagem",
            city="Recife",
            state="PE",
            country="Brasil",
        )

    def test_confirmed_city(self):
        record = make_record(
            cidade="Recife", estado="PE", pais="Brasil", endereco="Rua A, 1"
        )
        bucket, reason = lc.classify_record(record, self.recife)
        self.assertEqual(bucket, lc.CONFIRMED)
        self.assertIn("confirmada", reason)

    def test_city_match_is_accent_and_case_insensitive(self):
        record = make_record(cidade="RECIFE", estado="PE", pais="Brasil")
        bucket, _ = lc.classify_record(record, self.recife)
        self.assertEqual(bucket, lc.CONFIRMED)

    def test_state_name_matches_uf(self):
        spec = lc.LocationSpec(
            city="Recife", state="Pernambuco", country="Brasil"
        )
        record = make_record(cidade="Recife", estado="PE", pais="Brasil")
        bucket, _ = lc.classify_record(record, spec)
        self.assertEqual(bucket, lc.CONFIRMED)

    def test_city_from_address(self):
        record = make_record(
            endereco="Rua das Flores, 123 - Boa Viagem, Recife - PE"
        )
        bucket, reason = lc.classify_record(record, self.recife)
        self.assertEqual(bucket, lc.CONFIRMED)
        self.assertIn("endereço", reason)

    def test_outside_other_city(self):
        record = make_record(cidade="Olinda", estado="PE", pais="Brasil")
        bucket, reason = lc.classify_record(record, self.recife)
        self.assertEqual(bucket, lc.OUTSIDE)
        self.assertIn("Olinda", reason)

    def test_outside_other_neighborhood(self):
        record = make_record(
            cidade="Recife", estado="PE", pais="Brasil", bairro="Centro"
        )
        bucket, reason = lc.classify_record(record, self.boa_viagem)
        self.assertEqual(bucket, lc.OUTSIDE)
        self.assertIn("Centro", reason)

    def test_neighborhood_from_address(self):
        record = make_record(
            cidade="Recife",
            estado="PE",
            endereco="Av. Boa Viagem, 1000",
        )
        bucket, _ = lc.classify_record(record, self.boa_viagem)
        self.assertEqual(bucket, lc.CONFIRMED)

    def test_unverified_without_location_fields(self):
        record = make_record(nome_clinica="Clínica Virtual")
        bucket, _ = lc.classify_record(record, self.recife)
        self.assertEqual(bucket, lc.UNVERIFIED)

    def test_unverified_when_neighborhood_is_missing(self):
        record = make_record(cidade="Recife", estado="PE", endereco="Rua A, 1")
        bucket, reason = lc.classify_record(record, self.boa_viagem)
        self.assertEqual(bucket, lc.UNVERIFIED)
        self.assertIn("bairro", reason)

    def test_country_mismatch_is_outside(self):
        record = make_record(cidade="Lisboa", pais="Portugal")
        bucket, reason = lc.classify_record(record, self.recife)
        self.assertEqual(bucket, lc.OUTSIDE)
        self.assertIn("país", reason)

    def test_state_only_filter(self):
        spec = lc.LocationSpec(state="PE")
        self.assertEqual(
            lc.classify_record(make_record(estado="PE"), spec)[0], lc.CONFIRMED
        )
        self.assertEqual(
            lc.classify_record(make_record(estado="BA"), spec)[0], lc.OUTSIDE
        )
        self.assertEqual(
            lc.classify_record(make_record(), spec)[0], lc.UNVERIFIED
        )

    def test_country_only_filter(self):
        spec = lc.LocationSpec(country="Brasil")
        self.assertEqual(
            lc.classify_record(make_record(pais="Brasil"), spec)[0],
            lc.CONFIRMED,
        )
        self.assertEqual(
            lc.classify_record(make_record(pais="Portugal"), spec)[0],
            lc.OUTSIDE,
        )

    def test_neighborhood_only_filter(self):
        spec = lc.LocationSpec(neighborhood="Boa Viagem")
        self.assertEqual(
            lc.classify_record(make_record(bairro="Boa Viagem"), spec)[0],
            lc.CONFIRMED,
        )
        self.assertEqual(
            lc.classify_record(make_record(bairro="Centro"), spec)[0],
            lc.OUTSIDE,
        )

    def test_contradictory_city_and_state_is_outside(self):
        record = make_record(cidade="Recife", estado="BA", pais="Brasil")
        bucket, _ = lc.classify_record(record, self.recife)
        self.assertEqual(bucket, lc.OUTSIDE)


class FilterFilesTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)
        self.input_path = self.tmp / "registros.json"
        self.records = [
            make_record(
                nome_clinica="Clínica Boa Viagem",
                cidade="Recife",
                estado="PE",
                pais="Brasil",
                bairro="Boa Viagem",
                endereco="Rua A, 1",
                url_fonte="https://fonte.example/1",
            ),
            make_record(
                nome_clinica="Clínica Centro",
                cidade="Recife",
                estado="PE",
                pais="Brasil",
                bairro="Centro",
                endereco="Rua B, 2",
                url_fonte="https://fonte.example/2",
            ),
            make_record(
                nome_clinica="Clínica Olinda",
                cidade="Olinda",
                estado="PE",
                pais="Brasil",
                bairro="Carmo",
                endereco="Rua C, 3",
                url_fonte="https://fonte.example/3",
            ),
            make_record(
                nome_clinica="Clínica Sem Endereço",
                pais="Brasil",
                url_fonte="https://fonte.example/4",
            ),
        ]
        write_json(self.input_path, self.records)

    def tearDown(self):
        self._temp.cleanup()

    def spec(self):
        return lc.LocationSpec(
            neighborhood="Boa Viagem",
            city="Recife",
            state="PE",
            country="Brasil",
        )

    def test_filter_writes_three_files(self):
        summary = pc.filter_csv(
            self.input_path, self.spec(), output_dir=self.tmp
        )

        self.assertEqual(summary["confirmed"], 1)
        self.assertEqual(summary["outside_area"], 2)
        self.assertEqual(summary["unverified"], 1)

        confirmed = Path(summary["outputs"]["confirmados"])
        outside = Path(summary["outputs"]["fora_da_regiao"])
        unverified = Path(summary["outputs"]["nao_verificados"])
        self.assertTrue(confirmed.exists())
        self.assertTrue(outside.exists())
        self.assertTrue(unverified.exists())
        self.assertTrue(confirmed.read_bytes().startswith(b"\xef\xbb\xbf"))

        parsed = dd.read_csv_file(confirmed)
        self.assertEqual(parsed.headers, dd.DEFAULT_COLUMNS)
        self.assertEqual(parsed.rows[0][0], "Clínica Boa Viagem")
        self.assertEqual(
            [row[0] for row in dd.read_csv_file(outside).rows],
            ["Clínica Centro", "Clínica Olinda"],
        )

    def test_filter_preserves_address_and_create_keeps_branches(self):
        path = self.tmp / "branches.json"
        write_json(
            path,
            [
                make_record(
                    nome_clinica="Clínica Alfa",
                    telefone="(81) 3333-4444",
                    endereco="Rua A, 1",
                    bairro="Boa Viagem",
                    cidade="Recife",
                    estado="PE",
                    pais="Brasil",
                    url_fonte="https://fonte.example/a",
                ),
                make_record(
                    nome_clinica="Clínica Alfa",
                    telefone="(81) 3333-4444",
                    endereco="Rua B, 2",
                    bairro="Boa Viagem",
                    cidade="Recife",
                    estado="PE",
                    pais="Brasil",
                    url_fonte="https://fonte.example/b",
                ),
            ],
        )

        summary = pc.filter_csv(
            path, self.spec(), output_dir=self.tmp, prefix="branches"
        )
        confirmed = Path(summary["outputs"]["confirmados"])
        confirmed_master = Path(summary["masters"]["confirmados"])
        parsed = dd.read_csv_file(confirmed)
        parsed_master = dd.read_csv_file(confirmed_master)
        self.assertNotIn("endereco", parsed.headers)
        self.assertIn("endereco", parsed_master.headers)
        self.assertEqual(len(parsed.rows), 2)
        self.assertEqual(len(parsed_master.rows), 2)

        final = self.tmp / "branches_final.csv"
        result = pc.create_csv(confirmed, final)
        final_parsed = dd.read_csv_file(final)
        final_master = dd.read_csv_file(result["master"])

        self.assertEqual(result["records_written"], 2)
        self.assertEqual(result["exact_duplicates_removed"], 0)
        self.assertEqual(result["suspected_duplicates_kept"], 1)
        self.assertEqual(len(final_parsed.rows), 2)
        self.assertEqual(len(final_master.rows), 2)

    def test_filter_skips_empty_bucket_files(self):
        records = [self.records[0]]
        write_json(self.input_path, records)

        summary = pc.filter_csv(
            self.input_path, self.spec(), output_dir=self.tmp
        )

        self.assertIsNone(summary["outputs"]["fora_da_regiao"])
        self.assertIsNone(summary["outputs"]["nao_verificados"])
        self.assertFalse(
            (self.tmp / "clinicas_boa_viagem_fora_da_regiao.csv").exists()
        )

    def test_filter_empty_input_raises_without_files(self):
        empty = self.tmp / "vazio.json"
        write_json(empty, [])

        with self.assertRaises(dd.ClinicFinderError):
            pc.filter_csv(empty, self.spec(), output_dir=self.tmp)

        self.assertEqual(list(self.tmp.glob("clinicas_*.csv")), [])

    def test_filter_dry_run_writes_nothing(self):
        summary = pc.filter_csv(
            self.input_path,
            self.spec(),
            output_dir=self.tmp,
            dry_run=True,
        )

        self.assertTrue(summary["dry_run"])
        self.assertEqual(summary["confirmed"], 1)
        self.assertEqual(list(self.tmp.glob("clinicas_*.csv")), [])

    def test_filter_refuses_existing_output_and_force_overwrites(self):
        target = self.tmp / "clinicas_boa_viagem_confirmados.csv"
        target.write_text("conteudo antigo", encoding="utf-8")

        with self.assertRaises(dd.ClinicFinderError):
            pc.filter_csv(self.input_path, self.spec(), output_dir=self.tmp)

        summary = pc.filter_csv(
            self.input_path, self.spec(), output_dir=self.tmp, force=True
        )
        backup = Path(str(target) + ".bak")
        self.assertTrue(backup.exists())
        self.assertEqual(
            backup.read_text(encoding="utf-8"), "conteudo antigo"
        )
        self.assertIn(str(target), summary["backups"])
        self.assertNotEqual(
            target.read_text(encoding="utf-8"), "conteudo antigo"
        )

    def test_filter_report_has_reasons(self):
        report = self.tmp / "classificacao.csv"
        pc.filter_csv(
            self.input_path,
            self.spec(),
            output_dir=self.tmp,
            report_path=report,
        )

        parsed = dd.read_csv_file(report)
        self.assertEqual(parsed.headers, pc.FILTER_REPORT_HEADERS)
        self.assertEqual(len(parsed.rows), 4)
        classifications = [row[0] for row in parsed.rows]
        self.assertIn("confirmado", classifications)
        self.assertIn("fora_da_regiao", classifications)
        self.assertIn("nao_verificado", classifications)

    def test_filter_requires_a_location(self):
        with self.assertRaises(dd.ClinicFinderError):
            pc.filter_csv(
                self.input_path, lc.LocationSpec(), output_dir=self.tmp
            )

    def test_custom_prefix(self):
        summary = pc.filter_csv(
            self.input_path,
            self.spec(),
            output_dir=self.tmp,
            prefix="clinicas_recife_teste",
        )

        self.assertTrue(
            Path(summary["outputs"]["confirmados"]).name.startswith(
                "clinicas_recife_teste"
            )
        )

    def test_default_prefix_uses_neighborhood(self):
        self.assertEqual(
            lc.default_prefix(self.spec()), "clinicas_boa_viagem"
        )


if __name__ == "__main__":
    unittest.main()
