import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import deduplicate as dd
import process_csv as pc
import validation as vd


def make_record(**overrides):
    record = {column: "" for column in dd.STANDARD_COLUMNS}
    record.update(overrides)
    return record


def clean_record(**overrides):
    base = dict(
        nome_clinica="Clínica CLI",
        especialidade="Clínica médica",
        endereco="Rua A, 1",
        bairro="Boa Viagem",
        cidade="Recife",
        estado="PE",
        pais="Brasil",
        telefone="(81) 3333-4444",
        whatsapp="",
        email="contato@cli.example",
        site="https://cli.example",
        url_fonte="https://fonte.example/cli",
        instagram="https://instagram.com/cli",
        linkedin="https://linkedin.com/company/cli",
        whatsapp_confirmado="nao_verificado",
    )
    base.update(overrides)
    return base


def run_cli(argv):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = pc.main(argv)
    return code, json.loads(buffer.getvalue())


class CliTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)
        self.input_path = self.tmp / "registros.json"
        self.input_path.write_text(
            json.dumps([clean_record()], ensure_ascii=False),
            encoding="utf-8",
        )

    def tearDown(self):
        self._temp.cleanup()

    def test_create_command(self):
        output = self.tmp / "clinicas.csv"
        code, summary = run_cli(
            [
                "create",
                "--input",
                str(self.input_path),
                "--output",
                str(output),
            ]
        )

        self.assertEqual(code, 0)
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["mode"], "create")
        self.assertTrue(output.exists())

    def test_create_command_with_semicolon_delimiter(self):
        output = self.tmp / "clinicas_excel.csv"
        code, summary = run_cli(
            [
                "create",
                "--input",
                str(self.input_path),
                "--output",
                str(output),
                "--delimiter",
                ";",
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual(summary["delimiter"], ";")
        text = output.read_text(encoding="utf-8-sig")
        self.assertTrue(text.splitlines()[0].startswith("clinica;telefone;"))
        self.assertEqual(dd.read_csv_file(output).headers, dd.VISIBLE_COLUMNS)

    @unittest.skipUnless(
        importlib.util.find_spec("openpyxl") is not None,
        "openpyxl não instalado",
    )
    def test_create_command_writes_xlsx_automatically(self):
        output = self.tmp / "clinicas_auto.csv"
        code, summary = run_cli(
            [
                "create",
                "--input",
                str(self.input_path),
                "--output",
                str(output),
            ]
        )

        self.assertEqual(code, 0)
        xlsx = output.with_suffix(".xlsx")
        self.assertEqual(summary["xlsx"], str(xlsx))
        self.assertTrue(xlsx.exists())

    @unittest.skipUnless(
        importlib.util.find_spec("openpyxl") is not None,
        "openpyxl não instalado",
    )
    def test_create_regenerates_orphan_xlsx_without_force(self):
        from openpyxl import load_workbook

        output = self.tmp / "clinicas_orfao.csv"
        pc.create_csv(self.input_path, output)
        xlsx = output.with_suffix(".xlsx")
        self.assertTrue(xlsx.exists())
        output.unlink()
        output.with_name(output.stem + "_master.csv").unlink()
        xlsx.write_bytes(b"lixo")

        summary = pc.create_csv(self.input_path, output)

        self.assertEqual(summary["xlsx"], str(xlsx))
        self.assertTrue(xlsx.exists())
        self.assertEqual(load_workbook(xlsx).active["A1"].value, "clinica")

    def test_update_visible_output_without_visible_is_a_clear_error(self):
        visible = self.tmp / "clinicas.csv"
        summary = pc.create_csv(self.input_path, visible)

        with self.assertRaises(dd.ClinicFinderError) as context:
            pc.update_master(
                summary["master"],
                self.input_path,
                visible_output=self.tmp / "saida.csv",
            )

        self.assertIn("--visible", str(context.exception))

    def test_auto_xlsx_uses_alternate_when_original_is_locked(self):
        from unittest.mock import patch

        import export_xlsx as xl

        visible = self.tmp / "travado.csv"
        summary = pc.create_csv(self.input_path, visible)
        real_export = xl.export_xlsx
        calls = []

        def fake_export(visible_path, output_path, **kwargs):
            calls.append(str(output_path))
            if len(calls) == 1:
                raise PermissionError("arquivo em uso")
            return real_export(visible_path, output_path, **kwargs)

        with patch.object(xl, "export_xlsx", side_effect=fake_export):
            alternate, warnings = pc._auto_xlsx(
                visible, summary["master"]
            )

        self.assertIsNotNone(alternate)
        self.assertTrue(str(alternate).endswith("_2.xlsx"))
        self.assertTrue(alternate.exists())
        self.assertTrue(any("em uso" in item for item in warnings))

    def test_create_command_returns_2_on_error(self):
        code, summary = run_cli(
            [
                "create",
                "--input",
                str(self.tmp / "nao_existe.json"),
                "--output",
                str(self.tmp / "saida.csv"),
            ]
        )

        self.assertEqual(code, 2)
        self.assertFalse(summary["ok"])
        self.assertIn("não encontrado", summary["error"])

    def test_inspect_command(self):
        csv_path = self.tmp / "clinicas.csv"
        pc.create_csv(self.input_path, csv_path)

        code, summary = run_cli(["inspect", "--input", str(csv_path)])

        self.assertEqual(code, 0)
        self.assertEqual(summary["mode"], "inspect")
        self.assertEqual(summary["headers"], dd.DEFAULT_COLUMNS)

    def test_merge_add_compact_columns_cli(self):
        existing = self.tmp / "Clinicas PE.csv"
        dd.write_csv_file(
            existing,
            ["clinica", "telefone", "email", "fonte", "instagram", "linkedin"],
            [["Clínica Antiga", "", "", "", "", ""]],
        )
        output = self.tmp / "novo.csv"
        code, summary = run_cli(
            [
                "merge",
                "--input",
                str(self.input_path),
                "--into",
                str(existing),
                "--output",
                str(output),
                "--add-compact-columns",
            ]
        )

        self.assertEqual(code, 0)
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["added_columns"], [])
        self.assertEqual(
            dd.read_csv_file(output).headers,
            [
                "clinica",
                "telefone",
                "email",
                "fonte",
                "instagram",
                "linkedin",
            ],
        )
        master = dd.read_csv_file(summary["master_output"])
        self.assertIn("whatsapp_confirmado", master.headers)
        self.assertIn("endereco", master.headers)

    def test_filter_command(self):
        code, summary = run_cli(
            [
                "filter",
                "--input",
                str(self.input_path),
                "--location",
                "Boa Viagem, Recife, PE, Brasil",
                "--output-dir",
                str(self.tmp),
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual(summary["mode"], "filter")
        self.assertEqual(summary["confirmed"], 1)
        self.assertTrue(
            (self.tmp / "clinicas_boa_viagem_confirmados.csv").exists()
        )

    def test_filter_command_requires_location(self):
        code, summary = run_cli(
            [
                "filter",
                "--input",
                str(self.input_path),
                "--output-dir",
                str(self.tmp),
            ]
        )

        self.assertEqual(code, 2)
        self.assertFalse(summary["ok"])

    def test_filter_accepts_flags(self):
        code, summary = run_cli(
            [
                "filter",
                "--input",
                str(self.input_path),
                "--city",
                "Recife",
                "--state",
                "Pernambuco",
                "--country",
                "Brasil",
                "--output-dir",
                str(self.tmp),
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual(summary["confirmed"], 1)
        self.assertEqual(summary["location"]["estado"], "Pernambuco")

    def test_validate_command_valid(self):
        code, summary = run_cli(
            ["validate", "--input", str(self.input_path)]
        )

        self.assertEqual(code, 0)
        self.assertTrue(summary["valid"])
        self.assertEqual(summary["records"], 1)

    def test_validate_compact_csv_has_no_location_warning(self):
        csv_path = self.tmp / "clinicas.csv"
        pc.create_csv(self.input_path, csv_path)

        code, summary = run_cli(["validate", "--input", str(csv_path)])

        self.assertEqual(code, 0)
        self.assertTrue(summary["valid"])
        self.assertTrue(summary["compact"])
        self.assertEqual(summary["warning_count"], 0)

    def test_validate_command_returns_3_on_error(self):
        broken = self.tmp / "quebrado.json"
        broken.write_text(
            json.dumps([make_record(nome_clinica="")], ensure_ascii=False),
            encoding="utf-8",
        )

        code, summary = run_cli(["validate", "--input", str(broken)])

        self.assertEqual(code, 3)
        self.assertFalse(summary["valid"])

    def test_validate_missing_source_returns_3(self):
        broken = self.tmp / "sem_fonte.json"
        broken.write_text(
            json.dumps([clean_record(url_fonte="")], ensure_ascii=False),
            encoding="utf-8",
        )

        code, summary = run_cli(["validate", "--input", str(broken)])

        self.assertEqual(code, 3)
        self.assertFalse(summary["valid"])
        self.assertGreaterEqual(summary["error_count"], 1)

    def test_validate_strict_returns_3_on_warning(self):
        warn = self.tmp / "aviso.json"
        warn.write_text(
            json.dumps([clean_record(email="invalido")], ensure_ascii=False),
            encoding="utf-8",
        )

        code, _ = run_cli(["validate", "--input", str(warn)])
        self.assertEqual(code, 0)

        code, _ = run_cli(["validate", "--input", str(warn), "--strict"])
        self.assertEqual(code, 3)

    def test_validate_writes_report(self):
        report = self.tmp / "problemas.csv"
        code, summary = run_cli(
            [
                "validate",
                "--input",
                str(self.input_path),
                "--report",
                str(report),
            ]
        )

        self.assertEqual(code, 0)
        self.assertEqual(summary["report"], str(report))
        parsed = dd.read_csv_file(report)
        self.assertEqual(parsed.headers, vd.ISSUE_HEADERS)


if __name__ == "__main__":
    unittest.main()
