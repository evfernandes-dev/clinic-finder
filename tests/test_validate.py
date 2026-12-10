import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import deduplicate as dd
import validation as vd


def make_record(**overrides):
    record = {column: "" for column in dd.STANDARD_COLUMNS}
    record.update(overrides)
    return record


def clean_record(**overrides):
    base = dict(
        nome_clinica="Clínica Exemplo",
        especialidade="Clínica médica",
        endereco="Rua A, 1",
        bairro="Centro",
        cidade="Recife",
        estado="PE",
        pais="Brasil",
        telefone="(81) 3333-4444",
        whatsapp="https://wa.me/5581999998888",
        email="contato@exemplo.example",
        site="https://exemplo.example",
        url_fonte="https://fonte.example/clinica",
        instagram="https://instagram.com/exemplo",
        linkedin="https://linkedin.com/company/exemplo",
        whatsapp_confirmado="sim",
        tipo="clinica",
        status_ativo="sim",
        verificado_em="2026-12-07",
        observacao="manter",
    )
    base.update(overrides)
    return base


class ValidateRecordsTests(unittest.TestCase):
    def test_clean_batch_is_valid(self):
        result = vd.validate_records([clean_record()])

        self.assertEqual(result["errors"], 0)
        self.assertEqual(result["warnings"], 0)
        self.assertEqual(result["records"], 1)
        self.assertEqual(result["completeness_score"], 100.0)

    def test_missing_name_is_an_error(self):
        result = vd.validate_records([clean_record(nome_clinica="")])

        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["issues"][0]["campo"], "nome_clinica")
        self.assertEqual(result["issues"][0]["severidade"], vd.SEVERITY_ERROR)

    def test_missing_source_is_an_error(self):
        result = vd.validate_records([clean_record(url_fonte="")])

        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["warnings"], 0)
        self.assertEqual(result["issues"][0]["campo"], "url_fonte")
        self.assertEqual(
            result["issues"][0]["severidade"], vd.SEVERITY_ERROR
        )

    def test_malformed_fields_are_warnings(self):
        result = vd.validate_records(
            [
                clean_record(
                    url_fonte="fonte.example/clinica",
                    site="site sem esquema",
                    email="invalido",
                    telefone="abc",
                )
            ]
        )

        self.assertEqual(result["errors"], 0)
        self.assertGreaterEqual(result["warnings"], 4)
        fields = {item["campo"] for item in result["issues"]}
        self.assertTrue(
            {"url_fonte", "site", "email", "telefone"} <= fields
        )

    def test_whatsapp_equal_to_phone_is_info(self):
        result = vd.validate_records(
            [clean_record(whatsapp="(81) 3333-4444")]
        )

        self.assertEqual(result["info"], 1)
        self.assertEqual(result["issues"][0]["campo"], "whatsapp")

    def test_missing_city_and_address_is_a_warning(self):
        result = vd.validate_records(
            [clean_record(cidade="", endereco="", bairro="")]
        )

        self.assertEqual(result["warnings"], 1)
        self.assertEqual(result["issues"][0]["campo"], "endereco")

    def test_invalid_whatsapp_status_is_a_warning(self):
        result = vd.validate_records(
            [clean_record(whatsapp_confirmado="talvez")]
        )

        self.assertEqual(result["warnings"], 1)
        self.assertEqual(
            result["issues"][0]["campo"], "whatsapp_confirmado"
        )

    def test_confirmed_whatsapp_without_number_is_a_warning(self):
        result = vd.validate_records(
            [
                clean_record(
                    telefone="",
                    whatsapp="",
                    whatsapp_confirmado="sim",
                )
            ]
        )

        self.assertEqual(result["warnings"], 1)
        self.assertEqual(
            result["issues"][0]["campo"], "whatsapp_confirmado"
        )

    def test_invalid_brazilian_state_is_a_warning(self):
        result = vd.validate_records(
            [clean_record(pais="Brasil", estado="XX")]
        )

        self.assertEqual(result["warnings"], 1)
        self.assertEqual(result["issues"][0]["campo"], "estado")

    def test_exact_duplicate_is_reported(self):
        record = clean_record(
            nome_clinica="Clínica Duplicada",
            telefone="(81) 3333-4444",
        )
        result = vd.validate_records([record, dict(record)])

        self.assertEqual(result["exact_duplicates"], 1)
        self.assertEqual(result["warnings"], 1)
        self.assertIn("duplicata exata", result["issues"][0]["mensagem"])

    def test_field_completeness(self):
        result = vd.validate_records(
            [
                clean_record(),
                clean_record(email="", whatsapp=""),
            ]
        )

        completeness = result["field_completeness"]
        self.assertEqual(completeness["nome_clinica"]["percentual"], 100.0)
        self.assertEqual(completeness["email"]["preenchidos"], 1)
        self.assertEqual(completeness["email"]["percentual"], 50.0)
        self.assertLess(result["completeness_score"], 100.0)

    def test_compact_batch_does_not_warn_about_dropped_location(self):
        result = vd.validate_records(
            [clean_record(cidade="", bairro="")],
            compact=True,
        )

        self.assertEqual(result["warnings"], 0)
        self.assertEqual(result["completeness_score"], 100.0)

    def test_sanitize_downgrades_negative_whatsapp_evidence(self):
        clean, issues = vd.sanitize_record(
            clean_record(
                whatsapp="",
                whatsapp_confirmado="sim",
                whatsapp_evidencia="Não temos WhatsApp para contato",
            )
        )

        self.assertEqual(clean["whatsapp_confirmado"], "nao_verificado")
        self.assertEqual(clean["whatsapp_evidencia"], "")
        self.assertTrue(issues)

    def test_sanitize_lowercases_confirmed_status(self):
        clean, issues = vd.sanitize_record(
            clean_record(whatsapp_confirmado="SIM")
        )

        self.assertEqual(clean["whatsapp_confirmado"], "sim")
        self.assertFalse(issues)

    def test_empty_batch_is_an_error(self):
        result = vd.validate_records([])

        self.assertEqual(result["records"], 0)
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["issues"][0]["campo"], "registros")
        self.assertEqual(result["completeness_score"], 0.0)


class IssuesReportTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def test_report_has_headers_and_rows(self):
        result = vd.validate_records(
            [clean_record(nome_clinica="", url_fonte="")]
        )
        report = self.tmp / "problemas.csv"
        vd.write_issues_report(report, result["issues"])

        parsed = dd.read_csv_file(report)
        self.assertEqual(parsed.headers, vd.ISSUE_HEADERS)
        self.assertEqual(len(parsed.rows), 2)
        self.assertEqual(parsed.rows[0][2], "nome_clinica")


if __name__ == "__main__":
    unittest.main()
