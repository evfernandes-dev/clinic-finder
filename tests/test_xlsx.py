import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import deduplicate as dd
import export_xlsx as xl

HAS_OPENPYXL = importlib.util.find_spec("openpyxl") is not None


@unittest.skipUnless(HAS_OPENPYXL, "openpyxl não instalado")
class XlsxExportTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)
        self.csv_path = self.tmp / "clinicas.csv"
        dd.write_csv_file(
            self.csv_path,
            ["clinica", "telefone", "whatsapp_confirmado"],
            [
                ["Clínica Verde", "(81) 99999-8888", "sim"],
                ["Clínica Sem", "(81) 3333-4444", "nao"],
            ],
        )

    def tearDown(self):
        self._temp.cleanup()

    def test_confirmed_whatsapp_row_is_green(self):
        from openpyxl import load_workbook

        output = self.tmp / "clinicas.xlsx"
        summary = xl.export_xlsx(self.csv_path, output)

        self.assertEqual(summary["whatsapp_confirmed_rows"], 1)
        workbook = load_workbook(output)
        sheet = workbook.active
        self.assertEqual(sheet["A1"].value, "clinica")
        self.assertEqual(sheet["B2"].fill.start_color.rgb, "00C6EFCE")
        self.assertEqual(sheet["C2"].fill.start_color.rgb, "00C6EFCE")
        self.assertNotEqual(sheet["B3"].fill.start_color.rgb, "00C6EFCE")

    def test_formula_like_values_are_text_in_xlsx(self):
        from openpyxl import load_workbook

        csv_path = self.tmp / "formulas.csv"
        dd.write_csv_file(
            csv_path,
            ["clinica", "telefone", "whatsapp_confirmado"],
            [
                ["=1+1", "+55 (81) 99999-8888", "sim"],
                ["-abc", "@SUM(1,1)", "sim"],
            ],
        )
        output = self.tmp / "formulas.xlsx"

        xl.export_xlsx(csv_path, output)
        sheet = load_workbook(output).active

        self.assertEqual(sheet["A2"].value, "=1+1")
        self.assertEqual(sheet["A2"].data_type, "s")
        self.assertEqual(sheet["B2"].value, "+55 (81) 99999-8888")
        self.assertEqual(sheet["B2"].data_type, "s")
        self.assertEqual(sheet["A3"].value, "-abc")
        self.assertEqual(sheet["A3"].data_type, "s")
        self.assertEqual(sheet["B3"].value, "@SUM(1,1)")
        self.assertEqual(sheet["B3"].data_type, "s")

    def test_refuses_overwrite_without_force(self):
        output = self.tmp / "clinicas.xlsx"
        output.write_text("existente", encoding="utf-8")

        with self.assertRaises(dd.ClinicFinderError):
            xl.export_xlsx(self.csv_path, output)

    def test_dry_run_writes_nothing(self):
        output = self.tmp / "clinicas.xlsx"
        summary = xl.export_xlsx(self.csv_path, output, dry_run=True)

        self.assertTrue(summary["dry_run"])
        self.assertFalse(output.exists())

    def test_without_status_column_has_warning(self):
        csv_path = self.tmp / "sem_status.csv"
        dd.write_csv_file(
            csv_path,
            ["clinica", "telefone"],
            [["Clínica X", "(81) 3333-4444"]],
        )

        summary = xl.export_xlsx(csv_path, self.tmp / "sem_status.xlsx")

        self.assertEqual(summary["whatsapp_confirmed_rows"], 0)
        self.assertTrue(summary["warnings"])


if __name__ == "__main__":
    unittest.main()
