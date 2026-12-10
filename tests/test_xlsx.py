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
VISIBLE = dd.VISIBLE_COLUMNS


def master_row(**overrides):
    record = {
        "nome_clinica": "",
        "telefone": "",
        "email": "",
        "url_fonte": "",
        "instagram": "",
        "linkedin": "",
        "observacao": "",
        "endereco": "",
        "bairro": "",
        "cidade": "",
        "estado": "",
        "pais": "",
        "especialidade": "",
        "tipo": "nao_verificado",
        "status_ativo": "nao_verificado",
        "verificado_em": "",
        "whatsapp_confirmado": "",
        "whatsapp": "",
        "site": "",
    }
    record.update(overrides)
    return [record.get(dd.OUTPUT_FIELD_MAP[col], "") for col in dd.MASTER_COLUMNS]


@unittest.skipUnless(HAS_OPENPYXL, "openpyxl não instalado")
class XlsxExportTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)
        self.csv_path = self.tmp / "clinicas.csv"
        self.master_path = self.tmp / "clinicas_master.csv"
        dd.write_csv_file(
            self.csv_path,
            VISIBLE,
            [
                ["Clínica Verde", "(81) 99999-8888", "", "fonte", "", "", ""],
                ["Clínica Sem", "(81) 3333-4444", "", "fonte", "", "", ""],
            ],
        )
        dd.write_csv_file(
            self.master_path,
            dd.MASTER_COLUMNS,
            [
                master_row(
                    nome_clinica="Clínica Verde",
                    telefone="(81) 99999-8888",
                    whatsapp_confirmado="sim",
                ),
                master_row(
                    nome_clinica="Clínica Sem",
                    telefone="(81) 3333-4444",
                    whatsapp_confirmado="nao",
                ),
            ],
        )

    def tearDown(self):
        self._temp.cleanup()

    def test_confirmed_whatsapp_row_is_green(self):
        from openpyxl import load_workbook

        output = self.tmp / "clinicas.xlsx"
        summary = xl.export_xlsx(
            self.csv_path, output, master_path=self.master_path
        )

        self.assertEqual(summary["whatsapp_confirmed_rows"], 1)
        workbook = load_workbook(output)
        sheet = workbook.active
        self.assertEqual(sheet["A1"].value, "clinica")
        self.assertEqual(sheet["A1"].fill.start_color.rgb[-6:], "000000")
        self.assertEqual(sheet["B2"].fill.start_color.rgb, "00C6EFCE")
        self.assertNotEqual(sheet["B3"].fill.start_color.rgb, "00C6EFCE")

    def test_formula_like_values_are_text_in_xlsx(self):
        from openpyxl import load_workbook

        csv_path = self.tmp / "formulas.csv"
        master_path = self.tmp / "formulas_master.csv"
        dd.write_csv_file(
            csv_path,
            VISIBLE,
            [
                ["=1+1", "+55 (81) 99999-8888", "", "", "", "", ""],
                ["-abc", "@SUM(1,1)", "", "", "", "", ""],
            ],
        )
        dd.write_csv_file(
            master_path,
            dd.MASTER_COLUMNS,
            [
                master_row(
                    nome_clinica="=1+1",
                    telefone="+55 (81) 99999-8888",
                    whatsapp_confirmado="sim",
                ),
                master_row(
                    nome_clinica="-abc",
                    telefone="@SUM(1,1)",
                    whatsapp_confirmado="sim",
                ),
            ],
        )
        output = self.tmp / "formulas.xlsx"

        xl.export_xlsx(csv_path, output, master_path=master_path)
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
            xl.export_xlsx(
                self.csv_path, output, master_path=self.master_path
            )

    def test_dry_run_writes_nothing(self):
        output = self.tmp / "clinicas.xlsx"
        summary = xl.export_xlsx(
            self.csv_path, output, master_path=self.master_path, dry_run=True
        )

        self.assertTrue(summary["dry_run"])
        self.assertFalse(output.exists())

    def test_dry_run_with_existing_output_only_warns(self):
        output = self.tmp / "clinicas.xlsx"
        output.write_text("existente", encoding="utf-8")

        summary = xl.export_xlsx(
            self.csv_path,
            output,
            master_path=self.master_path,
            dry_run=True,
        )

        self.assertTrue(summary["dry_run"])
        self.assertEqual(output.read_text(encoding="utf-8"), "existente")
        self.assertTrue(
            any("não foi sobrescrito" in item for item in summary["warnings"])
        )

    def test_stdlib_backend_matches_visual_model(self):
        from openpyxl import load_workbook

        csv_path = self.tmp / "modelo.csv"
        master_path = self.tmp / "modelo_master.csv"
        dd.write_csv_file(
            csv_path,
            VISIBLE,
            [
                [
                    "Clínica Modelo",
                    "(81) 99999-8888",
                    "contato@modelo.example",
                    "https://fonte.example/pagina",
                    "https://instagram.com/modelo",
                    "https://linkedin.com/company/modelo",
                    "",
                ]
            ],
        )
        dd.write_csv_file(
            master_path,
            dd.MASTER_COLUMNS,
            [
                master_row(
                    nome_clinica="Clínica Modelo",
                    telefone="(81) 99999-8888",
                    whatsapp_confirmado="sim",
                )
            ],
        )
        output = self.tmp / "modelo.xlsx"

        summary = xl.export_xlsx(
            csv_path,
            output,
            master_path=master_path,
            backend="stdlib",
        )

        self.assertEqual(summary["backend"], "stdlib")
        sheet = load_workbook(output).active
        self.assertEqual(sheet["A1"].value, "clinica")
        self.assertTrue(sheet["A1"].font.bold)
        self.assertTrue(
            str(sheet["A1"].fill.start_color.rgb).endswith("000000")
        )
        self.assertTrue(
            str(sheet["B2"].fill.start_color.rgb).endswith("C6EFCE")
        )
        self.assertEqual(sheet["B2"].border.left.style, "thin")
        self.assertEqual(sheet["D2"].value, "fonte.example")
        self.assertEqual(
            sheet["D2"].hyperlink.target, "https://fonte.example/pagina"
        )
        self.assertEqual(sheet["E2"].value, "instagram.com")
        self.assertEqual(
            sheet["E2"].hyperlink.target, "https://instagram.com/modelo"
        )
        self.assertEqual(sheet["A2"].alignment.vertical, "top")
        self.assertEqual(sheet.column_dimensions["A"].width, 18.0)
        self.assertEqual(sheet.freeze_panes, "A2")

    def test_without_master_has_warning(self):
        csv_path = self.tmp / "sem_master.csv"
        dd.write_csv_file(
            csv_path,
            VISIBLE,
            [["Clínica X", "(81) 3333-4444", "", "", "", "", ""]],
        )

        summary = xl.export_xlsx(csv_path, self.tmp / "sem_master.xlsx")

        self.assertEqual(summary["whatsapp_confirmed_rows"], 0)
        self.assertTrue(summary["warnings"])


if __name__ == "__main__":
    unittest.main()
