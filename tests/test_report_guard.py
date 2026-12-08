import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import deduplicate as dd
import process_csv as pc


def make_record(**overrides):
    record = {column: "" for column in dd.STANDARD_COLUMNS}
    record.update(overrides)
    return record


class ReportGuardTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)
        self.input_path = self.tmp / "registros.json"
        self.input_path.write_text(
            json.dumps(
                [
                    make_record(
                        nome_clinica="Clínica Alfa",
                        telefone="(81) 3333-4444",
                        email="alfa@exemplo.example",
                        url_fonte="https://fonte.example/alfa",
                        endereco="Rua A, 1",
                        cidade="Recife",
                        whatsapp_confirmado="sim",
                    )
                ],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        self._temp.cleanup()

    def test_create_report_existing_requires_force_and_backs_up(self):
        output = self.tmp / "saida.csv"
        report = self.tmp / "relatorio.csv"
        report.write_text("KEEP-ME", encoding="utf-8")

        with self.assertRaises(dd.ClinicFinderError):
            pc.create_csv(self.input_path, output, report_path=report)
        self.assertEqual(report.read_text(encoding="utf-8"), "KEEP-ME")
        self.assertFalse(output.exists())

        summary = pc.create_csv(
            self.input_path, output, report_path=report, force=True
        )
        backup = Path(summary["report_backup"])
        self.assertTrue(backup.exists())
        self.assertEqual(backup.read_text(encoding="utf-8"), "KEEP-ME")
        self.assertNotEqual(report.read_text(encoding="utf-8"), "KEEP-ME")

    def test_create_report_cannot_equal_input_or_output(self):
        output = self.tmp / "saida.csv"

        with self.assertRaises(dd.ClinicFinderError):
            pc.create_csv(
                self.input_path, output, report_path=self.input_path
            )
        with self.assertRaises(dd.ClinicFinderError):
            pc.create_csv(self.input_path, output, report_path=output)
        self.assertFalse(output.exists())

    def test_merge_report_existing_requires_force(self):
        existing = self.tmp / "clinicas.csv"
        dd.write_csv_file(
            existing,
            dd.DEFAULT_COLUMNS,
            [["Clínica Antiga", "", "", "", "", "", "", ""]],
        )
        report = self.tmp / "relatorio.csv"
        report.write_text("KEEP-ME", encoding="utf-8")

        with self.assertRaises(dd.ClinicFinderError):
            pc.merge_csv(
                self.input_path,
                existing,
                report_path=report,
            )
        self.assertEqual(report.read_text(encoding="utf-8"), "KEEP-ME")
        self.assertFalse((self.tmp / "clinicas_atualizado.csv").exists())

    def test_filter_report_cannot_equal_a_target(self):
        report = self.tmp / "clinicas_recife_confirmados.csv"

        with self.assertRaises(dd.ClinicFinderError):
            pc.filter_csv(
                self.input_path,
                pc.parse_location("Recife"),
                output_dir=self.tmp,
                report_path=report,
            )
        self.assertFalse(report.exists())

    def test_deduplicate_report_cannot_equal_input(self):
        existing = self.tmp / "clinicas.csv"
        dd.write_csv_file(
            existing,
            dd.DEFAULT_COLUMNS,
            [["Clínica Antiga", "", "", "", "", "", "", ""]],
        )

        with self.assertRaises(dd.ClinicFinderError):
            dd.deduplicate_csv_file(
                existing,
                output_path=self.tmp / "saida.csv",
                report_path=existing,
            )
        self.assertFalse((self.tmp / "saida.csv").exists())

    def test_validate_report_existing_requires_force_and_backs_up(self):
        report = self.tmp / "problemas.csv"
        report.write_text("KEEP-ME", encoding="utf-8")

        with self.assertRaises(dd.ClinicFinderError):
            pc.validate_input(self.input_path, report_path=report)
        self.assertEqual(report.read_text(encoding="utf-8"), "KEEP-ME")

        summary = pc.validate_input(
            self.input_path, report_path=report, force=True
        )
        backup = Path(summary["report_backup"])
        self.assertTrue(backup.exists())
        self.assertEqual(backup.read_text(encoding="utf-8"), "KEEP-ME")
        self.assertNotEqual(report.read_text(encoding="utf-8"), "KEEP-ME")


if __name__ == "__main__":
    unittest.main()
