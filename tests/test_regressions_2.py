"""Reproductions for the two reported regressions."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import deduplicate as dd  # noqa: E402
import process_csv as pc  # noqa: E402


def make_record(**overrides):
    record = {
        "nome_clinica": "SemVerde",
        "especialidade": "clinica geral",
        "endereco": "",
        "bairro": "",
        "cidade": "Recife",
        "estado": "PE",
        "pais": "Brasil",
        "telefone": "(81) 3000-0003",
        "whatsapp": "",
        "email": "",
        "site": "",
        "url_fonte": "https://fonte-a.example/semverde",
        "instagram": "https://instagram.com/semverde",
        "linkedin": "https://linkedin.com/company/semverde",
        "whatsapp_confirmado": "nao_verificado",
        "tipo": "clinica",
        "status_ativo": "nao_verificado",
        "verificado_em": "",
        "observacao": "",
    }
    record.update(overrides)
    return record


class Regressions2Test(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def read(self, path):
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    def test_01_old_without_address_skips_merge_and_full_suspect(self):
        old = make_record()
        new = make_record(
            endereco="Rua B, 2",
            url_fonte="https://fonte-b.example/semverde",
        )
        old_json = self.tmp / "old.json"
        old_json.write_text(json.dumps([old]), encoding="utf-8")
        visible = self.tmp / "planilha.csv"
        master = self.tmp / "planilha_master.csv"
        pc.create_csv(old_json, visible, master_path=master)

        new_json = self.tmp / "new.json"
        new_json.write_text(json.dumps([new]), encoding="utf-8")
        suspects = self.tmp / "suspeitos.csv"
        result = pc.merge_csv(
            new_json,
            visible,
            master_path=master,
            output_path=self.tmp / "out.csv",
            master_output=self.tmp / "out_master.csv",
            suspects_path=suspects,
        )

        self.assertEqual(result["added"], 0, result)
        self.assertEqual(len(self.read(self.tmp / "out.csv")), 1)
        self.assertEqual(len(self.read(self.tmp / "out_master.csv")), 1)
        suspect_rows = self.read(suspects)
        self.assertEqual(len(suspect_rows), 1, suspect_rows)
        self.assertEqual(suspect_rows[0]["clinica"], "SemVerde")
        self.assertEqual(suspect_rows[0]["telefone"], "(81) 3000-0003")
        self.assertEqual(
            suspect_rows[0]["fonte"],
            "https://fonte-b.example/semverde",
        )
        self.assertEqual(suspect_rows[0]["endereco"], "Rua B, 2")
        self.assertIn("filial", suspect_rows[0]["motivo"].lower())

        # Known, different addresses still survive as branches.
        branch_old = make_record(
            nome_clinica="Clinica Filial",
            endereco="Rua A, 100",
            url_fonte="https://fonte-a.example/filial",
        )
        branch_new = make_record(
            nome_clinica="Clinica Filial",
            endereco="Rua C, 300",
            url_fonte="https://fonte-c.example/filial",
        )
        branch_visible = self.tmp / "filial.csv"
        branch_master = self.tmp / "filial_master.csv"
        branch_old_json = self.tmp / "branch_old.json"
        branch_old_json.write_text(json.dumps([branch_old]), encoding="utf-8")
        pc.create_csv(branch_old_json, branch_visible, master_path=branch_master)
        branch_new_json = self.tmp / "branch_new.json"
        branch_new_json.write_text(json.dumps([branch_new]), encoding="utf-8")
        branch = pc.merge_csv(
            branch_new_json,
            branch_visible,
            master_path=branch_master,
            output_path=self.tmp / "filial_out.csv",
            master_output=self.tmp / "filial_out_master.csv",
        )
        self.assertEqual(branch["added"], 1, branch)
        branch_master_rows = self.read(self.tmp / "filial_out_master.csv")
        self.assertEqual(
            {row["endereco"] for row in branch_master_rows},
            {"Rua A, 100", "Rua C, 300"},
        )

    def test_02_import_hyperlink_formula(self):
        import import_xlsx as ix
        from openpyxl import Workbook
        from openpyxl.styles import PatternFill

        workbook = Workbook()
        sheet = workbook.active
        headers = dd.VISIBLE_COLUMNS
        sheet.append(headers)
        sheet.append(
            [
                "SemVerde",
                "(81) 3000-0003",
                "",
                "",
                '=HYPERLINK("https://instagram.com/x","instagram.com")',
                "",
                "",
            ]
        )
        sheet["B2"].fill = PatternFill(
            start_color="C6EFCE", end_color="C6EFCE", fill_type="solid"
        )
        xlsx = self.tmp / "entrada.xlsx"
        workbook.save(xlsx)

        result = ix.import_xlsx(
            xlsx,
            self.tmp / "imported.csv",
            self.tmp / "imported_master.csv",
        )

        self.assertEqual(result["records"], 1, result)
        self.assertEqual(
            self.read(self.tmp / "imported.csv")[0]["instagram"],
            "https://instagram.com/x",
        )
        master = self.read(self.tmp / "imported_master.csv")[0]
        self.assertEqual(master["instagram"], "https://instagram.com/x")
        self.assertEqual(master["whatsapp_confirmado"], "sim")
        self.assertIn("verde", master["whatsapp_evidencia"].lower())


if __name__ == "__main__":
    unittest.main()
