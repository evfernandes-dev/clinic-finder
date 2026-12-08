"""Regression tests for the last six adjustments."""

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
import validation as vd  # noqa: E402

VISIBLE = dd.VISIBLE_COLUMNS


def make_record(**overrides):
    record = {
        "nome_clinica": "Clinica Teste",
        "especialidade": "cardiologia",
        "endereco": "Rua A, 100",
        "bairro": "Boa Viagem",
        "cidade": "Recife",
        "estado": "PE",
        "pais": "Brasil",
        "telefone": "(81) 3333-4444",
        "whatsapp": "",
        "email": "teste@example.com",
        "site": "https://example.com",
        "url_fonte": "https://example.com/contato",
        "instagram": "https://instagram.com/teste",
        "linkedin": "https://linkedin.com/company/teste",
        "whatsapp_confirmado": "nao_verificado",
        "whatsapp_evidencia": "",
        "tipo": "clinica",
        "status_ativo": "sim",
        "verificado_em": "2026-12-07",
        "observacao": "",
    }
    record.update(overrides)
    return record


class LastAdjustmentsTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def write_json(self, name, records):
        path = self.tmp / name
        path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
        return path

    def read(self, path):
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    def test_01_whatsapp_evidence_and_fallback(self):
        source = self.write_json(
            "whats.json",
            [
                make_record(
                    nome_clinica="Clinica Link",
                    whatsapp="https://wa.me/558133334444",
                    whatsapp_confirmado="sim",
                ),
                make_record(
                    nome_clinica="Clinica Texto",
                    endereco="Rua B, 200",
                    whatsapp_evidencia="A fonte informa: WhatsApp (81) 3333-4444",
                    whatsapp_confirmado="sim",
                ),
                make_record(
                    nome_clinica="Clinica Sem",
                    endereco="Rua C, 300",
                    whatsapp="(81) 3333-4444",
                    whatsapp_confirmado="sim",
                ),
            ],
        )
        visible = self.tmp / "whats.csv"
        master = self.tmp / "whats_master.csv"
        summary = pc.create_csv(source, visible, master_path=master)
        rows = {row["clinica"]: row for row in self.read(master)}

        self.assertEqual(summary["records_written"], 3, summary)
        self.assertIn("whatsapp_evidencia", dd.MASTER_COLUMNS)
        self.assertEqual(rows["Clinica Link"]["whatsapp_confirmado"], "sim")
        self.assertIn("wa.me", rows["Clinica Link"]["whatsapp_evidencia"])
        self.assertEqual(rows["Clinica Texto"]["whatsapp_confirmado"], "sim")
        self.assertIn("WhatsApp", rows["Clinica Texto"]["whatsapp_evidencia"])
        self.assertEqual(
            rows["Clinica Sem"]["whatsapp_confirmado"], "nao_verificado"
        )
        self.assertEqual(rows["Clinica Sem"]["whatsapp_evidencia"], "")

    def test_02_search_source_excluded_and_reported(self):
        bad = make_record(
            nome_clinica="Clinica Busca",
            url_fonte="https://www.google.com/search?q=clinica+recife",
        )
        good = make_record(nome_clinica="Clinica Boa", endereco="Rua B, 200")
        source = self.write_json("fontes.json", [bad, good])
        visible = self.tmp / "fontes.csv"
        master = self.tmp / "fontes_master.csv"
        report = self.tmp / "fontes_report.csv"
        summary = pc.create_csv(
            source, visible, master_path=master, report_path=report
        )

        self.assertEqual(summary["records_written"], 1, summary)
        self.assertNotIn(
            "Clinica Busca", {row["clinica"] for row in self.read(visible)}
        )
        self.assertEqual(
            summary["invalid_sources"][0]["record"]["nome_clinica"],
            "Clinica Busca",
        )
        quarantine = Path(summary["invalid_sources_file"])
        self.assertTrue(quarantine.exists())
        quarantined = self.read(quarantine)
        self.assertEqual(quarantined[0]["clinica"], "Clinica Busca")
        self.assertIn("resultados de busca", quarantined[0]["motivo"])
        report_rows = self.read(report)
        self.assertIn(
            "fonte_invalida", {row["tipo"] for row in report_rows}
        )

        # merge and update must have the same rule
        existing_visible = self.tmp / "merge.csv"
        existing_master = self.tmp / "merge_master.csv"
        pc.create_csv(
            self.write_json("base.json", [make_record(nome_clinica="Base")]),
            existing_visible,
            master_path=existing_master,
        )
        merge_report = self.tmp / "merge_report.csv"
        merged = pc.merge_csv(
            self.write_json("nova_busca.json", [bad]),
            existing_visible,
            master_path=existing_master,
            output_path=self.tmp / "merge_out.csv",
            master_output=self.tmp / "merge_out_master.csv",
            report_path=merge_report,
        )
        self.assertEqual(merged["added"], 0, merged)
        self.assertEqual(merged["invalid_sources"][0]["index"], 1)
        self.assertIn(
            "fonte_invalida",
            {row["tipo"] for row in self.read(merge_report)},
        )

        update = self.write_json(
            "update_base.json",
            [make_record(nome_clinica="Base", email="")],
        )
        pc.create_csv(update, self.tmp / "u.csv", master_path=self.tmp / "u_master.csv")
        updated = pc.update_master(
            self.tmp / "u_master.csv",
            self.write_json("update_bad.json", [bad]),
            master_output=self.tmp / "u_out_master.csv",
            report_path=self.tmp / "u_report.csv",
        )
        self.assertEqual(updated["updated"], 0, updated)
        self.assertEqual(updated["invalid_sources"][0]["index"], 1)
        self.assertIn(
            "fonte_invalida",
            {row["tipo"] for row in self.read(self.tmp / "u_report.csv")},
        )

    def test_03_maps_search_rejected_but_place_valid(self):
        self.assertTrue(
            vd.is_search_result_url(
                "https://www.google.com/maps/search/?api=1&query=clinica"
            )
        )
        self.assertFalse(
            vd.is_search_result_url(
                "https://www.google.com/maps/place/Clinica+Boa/123"
            )
        )
        place = make_record(
            nome_clinica="Clinica Maps Place",
            url_fonte="https://www.google.com/maps/place/Clinica+Boa/123",
        )
        search = make_record(
            nome_clinica="Clinica Maps Search",
            url_fonte="https://www.google.com/maps/search/?api=1&query=clinica",
        )
        source = self.write_json("maps.json", [place, search])
        summary = pc.create_csv(
            source, self.tmp / "maps.csv", master_path=self.tmp / "maps_master.csv"
        )
        self.assertEqual(summary["records_written"], 1, summary)
        self.assertEqual(
            {row["clinica"] for row in self.read(self.tmp / "maps.csv")},
            {"Clinica Maps Place"},
        )
        self.assertEqual(
            summary["invalid_sources"][0]["record"]["nome_clinica"],
            "Clinica Maps Search",
        )

    def test_04_states_reprocess_when_input_changes_with_backup(self):
        source = self.write_json(
            "estados.json",
            [make_record(nome_clinica="Clinica PE", cidade="Recife", estado="PE")],
        )
        progress = self.tmp / "progresso.json"
        out = self.tmp / "por_estado"
        first = pc.filter_states(
            source, ["PE"], output_dir=out, progress_path=progress
        )
        self.assertFalse(first["input_changed"])
        target = out / "clinicas_PE_confirmados.csv"
        old_content = target.read_text(encoding="utf-8-sig")

        source.write_text(
            json.dumps(
                [
                    make_record(
                        nome_clinica="Clinica PE Nova",
                        cidade="Recife",
                        estado="PE",
                    )
                ],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        second = pc.filter_states(
            source, ["PE"], output_dir=out, progress_path=progress
        )
        self.assertTrue(second["input_changed"], second)
        self.assertEqual(second["results"]["PE"]["status"], "done")
        backup = Path(str(target) + ".bak")
        self.assertTrue(backup.exists())
        self.assertEqual(backup.read_text(encoding="utf-8-sig"), old_content)
        self.assertIn("Clinica PE Nova", target.read_text(encoding="utf-8-sig"))

    def test_05_xlsx_links_show_domain_and_keep_full_target(self):
        import export_xlsx as xl
        from openpyxl import load_workbook

        source = self.write_json(
            "links.json",
            [
                make_record(
                    nome_clinica="Clinica Links",
                    url_fonte="https://clinica.example/contato",
                    instagram="https://instagram.com/clinica",
                    linkedin="https://linkedin.com/company/clinica",
                    whatsapp="https://wa.me/558133334444",
                    whatsapp_confirmado="sim",
                )
            ],
        )
        visible = self.tmp / "links.csv"
        master = self.tmp / "links_master.csv"
        pc.create_csv(source, visible, master_path=master)
        xlsx = self.tmp / "links.xlsx"
        xl.export_xlsx(visible, xlsx, master_path=master, force=True)
        sheet = load_workbook(xlsx).active

        for column, domain, target in (
            ("D2", "clinica.example", "https://clinica.example/contato"),
            ("E2", "instagram.com", "https://instagram.com/clinica"),
            ("F2", "linkedin.com", "https://linkedin.com/company/clinica"),
        ):
            self.assertEqual(sheet[column].value, domain)
            self.assertEqual(sheet[column].hyperlink.target, target)
            self.assertEqual(sheet[column].font.color.rgb[-6:], "0000FF")
            self.assertEqual(sheet[column].font.underline, "single")
        self.assertEqual(sheet["A1"].fill.start_color.rgb[-6:], "000000")
        self.assertEqual(
            self.read(visible)[0]["fonte"], "https://clinica.example/contato"
        )

        new = self.write_json(
            "links_nova.json",
            [make_record(nome_clinica="Clinica Nova", endereco="Rua B, 200")],
        )
        merged = pc.merge_csv(
            new,
            visible,
            master_path=master,
            output_path=self.tmp / "links_out.csv",
            master_output=self.tmp / "links_out_master.csv",
        )
        self.assertEqual(
            self.read(merged["output"])[0]["fonte"],
            "https://clinica.example/contato",
        )

    def test_06_weak_domains_skip_merge_update_and_xlsx_import(self):
        old = make_record(
            nome_clinica="Clinica Antiga",
            url_fonte="google.com",
            instagram="instagram.com",
            linkedin="",
            whatsapp="https://wa.me/558133334444",
            whatsapp_confirmado="sim",
        )
        source = self.write_json("fraca.json", [old])
        visible = self.tmp / "fraca.csv"
        master = self.tmp / "fraca_master.csv"
        pc.create_csv(source, visible, master_path=master)

        new = self.write_json(
            "fraca_nova.json",
            [
                make_record(
                    nome_clinica="Clinica Antiga",
                    url_fonte="https://clinica.example/contato",
                    instagram="https://instagram.com/clinica",
                    linkedin="https://linkedin.com/company/clinica",
                )
            ],
        )
        merged = pc.merge_csv(
            new,
            visible,
            master_path=master,
            output_path=self.tmp / "fraca_out.csv",
            master_output=self.tmp / "fraca_out_master.csv",
            suspects_path=self.tmp / "fraca_suspeitos.csv",
        )
        self.assertEqual(merged["added"], 0, merged)
        self.assertEqual(len(self.read(self.tmp / "fraca_out.csv")), 1)

        doubt_source = self.write_json(
            "duvida.json",
            [
                make_record(
                    nome_clinica="Clinica Duvida",
                    endereco="",
                    url_fonte="google.com",
                    instagram="instagram.com",
                    linkedin="",
                )
            ],
        )
        doubt_visible = self.tmp / "duvida.csv"
        doubt_master = self.tmp / "duvida_master.csv"
        pc.create_csv(doubt_source, doubt_visible, master_path=doubt_master)
        doubt_merge = pc.merge_csv(
            self.write_json(
                "duvida_nova.json",
                [make_record(nome_clinica="Clinica Duvida")],
            ),
            doubt_visible,
            master_path=doubt_master,
            output_path=self.tmp / "duvida_out.csv",
            master_output=self.tmp / "duvida_out_master.csv",
            suspects_path=self.tmp / "duvida_suspeitos.csv",
        )
        self.assertEqual(doubt_merge["added"], 0, doubt_merge)
        self.assertGreaterEqual(doubt_merge["suspected_duplicates_kept"], 1)
        self.assertTrue((self.tmp / "duvida_suspeitos.csv").exists())

        updated = pc.update_master(
            master,
            new,
            visible_path=visible,
            master_output=self.tmp / "fraca_upd_master.csv",
            visible_output=self.tmp / "fraca_upd.csv",
        )
        self.assertEqual(updated["updated"], 1, updated)
        updates = self.read(self.tmp / "fraca_upd_master.csv")[0]
        self.assertEqual(updates["fonte"], "https://clinica.example/contato")
        self.assertEqual(updates["instagram"], "https://instagram.com/clinica")
        self.assertEqual(updates["linkedin"], "https://linkedin.com/company/clinica")
        self.assertTrue(Path(str(master) + ".bak").exists())
        self.assertTrue(Path(str(visible) + ".bak").exists())

        # import the exported XLSX and recover hyperlink targets + green phone
        import export_xlsx as xl
        import import_xlsx as ix

        xlsx = self.tmp / "import.xlsx"
        xl.export_xlsx(
            self.tmp / "fraca_upd.csv",
            xlsx,
            master_path=self.tmp / "fraca_upd_master.csv",
        )
        imported = ix.import_xlsx(
            xlsx, self.tmp / "imported.csv", self.tmp / "imported_master.csv"
        )
        self.assertEqual(imported["records"], 1)
        imported_row = self.read(self.tmp / "imported_master.csv")[0]
        self.assertEqual(imported_row["fonte"], "https://clinica.example/contato")
        self.assertEqual(imported_row["whatsapp_confirmado"], "sim")
        self.assertIn("verde", imported_row["whatsapp_evidencia"].lower())
        self.assertEqual(
            self.read(self.tmp / "imported.csv")[0]["fonte"],
            "https://clinica.example/contato",
        )


if __name__ == "__main__":
    unittest.main()
