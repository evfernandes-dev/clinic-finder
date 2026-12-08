"""End-to-end checks for the final visible-sheet + master-CSV scope."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import deduplicate as dd  # noqa: E402
import process_csv as pc  # noqa: E402
from locate import BR_STATES, LocationSpec  # noqa: E402

VISIBLE = [
    "clinica",
    "telefone",
    "email",
    "fonte",
    "instagram",
    "linkedin",
    "observacao",
]
MASTER = dd.MASTER_COLUMNS


def make_record(**overrides):
    record = {
        "nome_clinica": "Clinica Exemplo",
        "especialidade": "clinica geral",
        "endereco": "Rua A, 100",
        "bairro": "Boa Viagem",
        "cidade": "Recife",
        "estado": "PE",
        "pais": "Brasil",
        "telefone": "(81) 3333-4444",
        "whatsapp": "https://wa.me/558133334444",
        "email": "contato@example.com",
        "site": "https://example.com",
        "url_fonte": "https://example.com/contato",
        "instagram": "https://instagram.com/clinica",
        "linkedin": "https://linkedin.com/company/clinica",
        "whatsapp_confirmado": "sim",
        "tipo": "clinica",
        "status_ativo": "sim",
        "verificado_em": "2026-12-07",
        "observacao": "manter",
    }
    record.update(overrides)
    return record


class FinalScopeTest(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def write_json(self, name, records):
        path = self.tmp / name
        path.write_text(
            json.dumps(records, ensure_ascii=False), encoding="utf-8"
        )
        return path

    def run_cli(self, *args):
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        process = subprocess.run(
            [sys.executable, "-B", *map(str, args)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )
        try:
            payload = json.loads(process.stdout)
        except json.JSONDecodeError:
            payload = {"stdout": process.stdout, "stderr": process.stderr}
        return process.returncode, payload

    def read_rows(self, path):
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    def create(self, name, records, *extra):
        source = self.write_json(name + ".json", records)
        visible = self.tmp / (name + ".csv")
        master = self.tmp / (name + "_master.csv")
        code, summary = self.run_cli(
            "scripts/process_csv.py",
            "create",
            "--input",
            source,
            "--output",
            visible,
            "--master",
            master,
            *extra,
        )
        return code, summary, visible, master

    def test_01_branches_survive_filter_create_merge(self):
        records = [
            make_record(endereco="Rua A, 100"),
            make_record(endereco="Rua A, 200"),
            make_record(endereco="Rua A, 300"),
        ]
        code, summary, visible, master = self.create("filiais", records[:2])
        self.assertEqual(code, 0, summary)
        self.assertEqual(len(self.read_rows(visible)), 2, summary)
        self.assertEqual(len(self.read_rows(master)), 2, summary)

        code, filtered = self.run_cli(
            "scripts/process_csv.py",
            "filter",
            "--input",
            self.tmp / "filiais.json",
            "--state",
            "PE",
            "--city",
            "Recife",
            "--output-dir",
            self.tmp / "filtro",
        )
        self.assertEqual(code, 0, filtered)
        self.assertEqual(filtered["confirmed"], 2, filtered)

        new = self.write_json("filiais_novas.json", [records[2]])
        code, merged = self.run_cli(
            "scripts/process_csv.py",
            "merge",
            "--input",
            new,
            "--into",
            visible,
            "--master",
            master,
            "--output",
            self.tmp / "filiais_atualizado.csv",
            "--master-output",
            self.tmp / "filiais_atualizado_master.csv",
        )
        self.assertEqual(code, 0, merged)
        self.assertEqual(merged["added"], 1, merged)
        self.assertEqual(len(self.read_rows(self.tmp / "filiais_atualizado.csv")), 3)

    def test_02_address_500_and_5000_are_different(self):
        code, summary, visible, _ = self.create(
            "numeros",
            [
                make_record(endereco="Rua A, 500"),
                make_record(endereco="Rua A, 5000"),
            ],
        )
        self.assertEqual(code, 0, summary)
        self.assertEqual(len(self.read_rows(visible)), 2, summary)

    def test_03_different_names_same_room_are_suspects(self):
        code, summary, visible, _ = self.create(
            "suspeitos",
            [
                make_record(nome_clinica="Clinica Alfa"),
                make_record(nome_clinica="Clinica Beta"),
            ],
            "--suspects",
            self.tmp / "suspeitos_arquivo.csv",
        )
        self.assertEqual(code, 0, summary)
        self.assertEqual(len(self.read_rows(visible)), 2, summary)
        self.assertGreaterEqual(summary["suspected_duplicates_kept"], 1)
        self.assertTrue((self.tmp / "suspeitos_arquivo.csv").exists())

    def test_04_old_row_without_address_goes_to_suspects(self):
        old = make_record(endereco="", nome_clinica="Clinica Antiga")
        code, summary, visible, master = self.create("antiga", [old])
        self.assertEqual(code, 0, summary)
        new = self.write_json(
            "nova_filial.json",
            [make_record(nome_clinica="Clinica Antiga", endereco="Rua B, 900")],
        )
        code, merged = self.run_cli(
            "scripts/process_csv.py",
            "merge",
            "--input",
            new,
            "--into",
            visible,
            "--master",
            master,
            "--output",
            self.tmp / "antiga_atualizado.csv",
            "--master-output",
            self.tmp / "antiga_atualizado_master.csv",
            "--suspects",
            self.tmp / "antiga_suspeitos.csv",
        )
        self.assertEqual(code, 0, merged)
        self.assertEqual(merged["added"], 0, merged)
        self.assertEqual(len(self.read_rows(self.tmp / "antiga_atualizado.csv")), 1)
        suspects = self.read_rows(self.tmp / "antiga_suspeitos.csv")
        self.assertEqual(len(suspects), 1, suspects)

    def test_05_merge_twice_adds_nothing_second_time(self):
        code, summary, visible, master = self.create(
            "idem", [make_record(nome_clinica="Clinica A")]
        )
        self.assertEqual(code, 0, summary)
        new = self.write_json(
            "idem_nova.json",
            [make_record(nome_clinica="Clinica B", endereco="Rua B, 200")],
        )
        code, first = self.run_cli(
            "scripts/process_csv.py",
            "merge",
            "--input",
            new,
            "--into",
            visible,
            "--master",
            master,
            "--output",
            self.tmp / "idem_1.csv",
            "--master-output",
            self.tmp / "idem_1_master.csv",
        )
        self.assertEqual(code, 0, first)
        self.assertEqual(first["added"], 1, first)
        code, second = self.run_cli(
            "scripts/process_csv.py",
            "merge",
            "--input",
            new,
            "--into",
            self.tmp / "idem_1.csv",
            "--master",
            self.tmp / "idem_1_master.csv",
            "--output",
            self.tmp / "idem_2.csv",
            "--master-output",
            self.tmp / "idem_2_master.csv",
        )
        self.assertEqual(code, 0, second)
        self.assertEqual(second["added"], 0, second)
        self.assertEqual(len(self.read_rows(self.tmp / "idem_1.csv")), 2)

    def test_06_report_guard_and_force_backup(self):
        source = self.write_json("report.json", [make_record()])
        report = self.tmp / "report.csv"
        report.write_text("KEEP", encoding="utf-8")
        code, summary = self.run_cli(
            "scripts/process_csv.py",
            "create",
            "--input",
            source,
            "--output",
            self.tmp / "report_out.csv",
            "--master",
            self.tmp / "report_master.csv",
            "--report",
            report,
        )
        self.assertEqual(code, 2, summary)
        self.assertEqual(report.read_text(encoding="utf-8"), "KEEP")
        code, summary = self.run_cli(
            "scripts/process_csv.py",
            "create",
            "--input",
            source,
            "--output",
            self.tmp / "report_out2.csv",
            "--master",
            self.tmp / "report_master2.csv",
            "--report",
            report,
            "--force",
        )
        self.assertEqual(code, 0, summary)
        self.assertTrue(Path(str(report) + ".bak").exists())
        code, summary = self.run_cli(
            "scripts/process_csv.py",
            "create",
            "--input",
            source,
            "--output",
            self.tmp / "same.csv",
            "--master",
            self.tmp / "same_master.csv",
            "--report",
            self.tmp / "same.csv",
        )
        self.assertEqual(code, 2, summary)

    def test_07_formulas_and_plus55(self):
        code, summary, visible, master = self.create(
            "formulas",
            [
                make_record(
                    nome_clinica="=1+1",
                    telefone="+55 (81) 3333-4444; +55 (81) 99999-8888",
                ),
                make_record(
                    nome_clinica="Clinica Formula",
                    telefone="+SUM(A1)",
                    endereco="Rua B, 200",
                ),
            ],
        )
        self.assertEqual(code, 0, summary)
        text = visible.read_text(encoding="utf-8-sig")
        self.assertIn("'=1+1", text)
        self.assertIn("+55 (81) 3333-4444; +55 (81) 99999-8888", text)
        self.assertNotIn("'+55", text)
        master_text = master.read_text(encoding="utf-8-sig")
        self.assertIn("'+SUM(A1)", master_text)

    def test_08_ragged_empty_and_missing_source(self):
        ragged = self.tmp / "ragged.csv"
        ragged.write_text(
            "clinica,telefone\nClinica A,123,extra\n", encoding="utf-8"
        )
        code, summary = self.run_cli(
            "scripts/process_csv.py", "validate", "--input", ragged
        )
        self.assertEqual(code, 2, summary)
        empty = self.write_json("vazio.json", [])
        code, summary = self.run_cli(
            "scripts/process_csv.py",
            "create",
            "--input",
            empty,
            "--output",
            self.tmp / "vazio.csv",
        )
        self.assertEqual(code, 2, summary)
        self.assertFalse((self.tmp / "vazio.csv").exists())
        no_source = self.write_json(
            "sem_fonte.json", [make_record(url_fonte="")]
        )
        code, summary = self.run_cli(
            "scripts/process_csv.py", "validate", "--input", no_source
        )
        self.assertEqual(code, 3, summary)

    def test_09_search_result_source_is_rejected(self):
        source = self.write_json(
            "busca.json",
            [
                make_record(
                    url_fonte="https://www.google.com/search?q=clinica+recife"
                )
            ],
        )
        code, summary = self.run_cli(
            "scripts/process_csv.py", "validate", "--input", source
        )
        self.assertEqual(code, 3, summary)
        fields = {issue["campo"] for issue in summary["issues"]}
        self.assertIn("url_fonte", fields)
        self.assertTrue(
            any("resultados de busca" in item["mensagem"] for item in summary["issues"])
        )

    def test_10_social_links_are_cleared_and_reported(self):
        code, summary, visible, master = self.create(
            "social",
            [
                make_record(
                    instagram="https://example.com/nao-instagram",
                    linkedin="https://linkedin.com/company/ok",
                )
            ],
        )
        self.assertEqual(code, 0, summary)
        rows = self.read_rows(visible)
        self.assertEqual(rows[0]["instagram"], "")
        self.assertEqual(rows[0]["linkedin"], "https://linkedin.com/company/ok")
        self.assertEqual(len(summary["social_issues"]), 1)
        raw = self.write_json(
            "social_raw.json",
            [make_record(instagram="https://example.com/x")],
        )
        code, validation = self.run_cli(
            "scripts/process_csv.py", "validate", "--input", raw
        )
        self.assertEqual(code, 0, validation)
        self.assertGreaterEqual(validation["warning_count"], 1)
        self.assertIn(
            "instagram", {issue["campo"] for issue in validation["issues"]}
        )

    def test_11_whatsapp_requires_wa_me_or_explicit(self):
        code, summary, _, master = self.create(
            "whats_sem",
            [
                make_record(
                    whatsapp="+55 (81) 3333-4444",
                    whatsapp_confirmado="sim",
                )
            ],
        )
        self.assertEqual(code, 0, summary)
        self.assertEqual(
            self.read_rows(master)[0]["whatsapp_confirmado"],
            "nao_verificado",
        )
        code, summary, _, master = self.create(
            "whats_com",
            [
                make_record(
                    whatsapp="https://wa.me/558133334444",
                    whatsapp_confirmado="sim",
                )
            ],
        )
        self.assertEqual(code, 0, summary)
        self.assertEqual(self.read_rows(master)[0]["whatsapp_confirmado"], "sim")

    def test_12_all_states_and_neighborhood_boundaries(self):
        self.assertEqual(len(BR_STATES), 27)
        for code in sorted(BR_STATES):
            record = make_record(
                nome_clinica=f"Clinica {code}",
                cidade="Capital",
                estado=code,
                bairro="Centro",
                endereco=f"Rua {code}, 10",
            )
            outcome = pc.split_records(
                [pc.map_record_to_standard(record)],
                LocationSpec(state=code),
            )
            self.assertEqual(len(outcome.confirmed), 1, code)
        boa_vista = pc.map_record_to_standard(
            make_record(
                nome_clinica="Clinica Boa Vista",
                cidade="Boa Vista",
                estado="RR",
                bairro="Centro",
            )
        )
        olinda = pc.map_record_to_standard(
            make_record(
                nome_clinica="Clinica Olinda",
                cidade="Olinda",
                estado="PE",
                bairro="Centro",
            )
        )
        spec = LocationSpec(
            neighborhood="Boa Viagem", city="Recife", state="PE", country="Brasil"
        )
        outcome = pc.split_records([boa_vista, olinda], spec)
        self.assertEqual(outcome.confirmed, [])
        self.assertEqual(len(outcome.outside), 2)

    def test_12b_multi_state_progress_resumes(self):
        records = [
            make_record(nome_clinica="Clinica PE", cidade="Recife", estado="PE"),
            make_record(nome_clinica="Clinica BA", cidade="Salvador", estado="BA"),
        ]
        source = self.write_json("estados.json", records)
        out = self.tmp / "estados"
        progress = self.tmp / "progresso.json"

        first = pc.filter_states(
            source,
            ["PE", "BA"],
            output_dir=out,
            progress_path=progress,
        )
        self.assertEqual(first["results"]["PE"]["status"], "done")
        self.assertEqual(first["results"]["BA"]["status"], "done")
        self.assertTrue(progress.exists())
        self.assertTrue((out / "clinicas_PE_confirmados.csv").exists())

        second = pc.filter_states(
            source,
            ["PE", "BA"],
            output_dir=out,
            progress_path=progress,
        )
        self.assertEqual(second["results"]["PE"]["status"], "skipped")
        self.assertEqual(second["results"]["BA"]["status"], "skipped")

    def test_12c_type_and_specialty_filter(self):
        source = self.write_json(
            "tipos.json",
            [
                make_record(
                    nome_clinica="Clinica Cardio",
                    especialidade="cardiologia",
                    tipo="clinica",
                ),
                make_record(
                    nome_clinica="Hospital Derma",
                    especialidade="dermatologia",
                    tipo="hospital",
                    endereco="Rua B, 200",
                ),
            ],
        )
        summary = pc.filter_csv(
            source,
            LocationSpec(state="PE", city="Recife"),
            output_dir=self.tmp / "tipos",
            type_filter=["clinica"],
            specialty="cardiologia",
        )

        self.assertEqual(summary["confirmed"], 1, summary)
        self.assertEqual(summary["excluded"], 1, summary)
        self.assertTrue(
            (self.tmp / "tipos" / "clinicas_recife_fora_do_filtro.csv").exists()
        )

    def test_13_visible_titles_survive_merge_update_xlsx(self):
        source = self.write_json(
            "titulos.json",
            [make_record(email="", nome_clinica="Clinica Titulo")],
        )
        visible = self.tmp / "titulos.csv"
        master = self.tmp / "titulos_master.csv"
        code, summary = self.run_cli(
            "scripts/process_csv.py",
            "create",
            "--input",
            source,
            "--output",
            visible,
            "--master",
            master,
        )
        self.assertEqual(code, 0, summary)
        self.assertEqual(
            list(self.read_rows(visible)[0].keys()), VISIBLE
        )
        incoming = self.write_json(
            "titulos_nova.json",
            [make_record(nome_clinica="Clinica Nova", endereco="Rua B, 200")],
        )
        code, merged = self.run_cli(
            "scripts/process_csv.py",
            "merge",
            "--input",
            incoming,
            "--into",
            visible,
            "--master",
            master,
            "--output",
            self.tmp / "titulos_2.csv",
            "--master-output",
            self.tmp / "titulos_2_master.csv",
        )
        self.assertEqual(code, 0, merged)
        self.assertEqual(
            list(self.read_rows(self.tmp / "titulos_2.csv")[0].keys()), VISIBLE
        )
        update = self.write_json(
            "titulos_update.json",
            [make_record(nome_clinica="Clinica Titulo", email="novo@example.com")],
        )
        code, updated = self.run_cli(
            "scripts/process_csv.py",
            "update",
            "--master",
            master,
            "--input",
            update,
            "--visible",
            visible,
            "--master-output",
            self.tmp / "titulos_3_master.csv",
            "--visible-output",
            self.tmp / "titulos_3.csv",
        )
        self.assertEqual(code, 0, updated)
        self.assertEqual(updated["updated"], 1, updated)
        self.assertEqual(
            list(self.read_rows(self.tmp / "titulos_3.csv")[0].keys()), VISIBLE
        )
        code, xlsx = self.run_cli(
            "scripts/export_xlsx.py",
            "--input",
            self.tmp / "titulos_2.csv",
            "--master",
            self.tmp / "titulos_2_master.csv",
            "--output",
            self.tmp / "titulos.xlsx",
            "--force",
        )
        self.assertEqual(code, 0, xlsx)
        from openpyxl import load_workbook

        sheet = load_workbook(self.tmp / "titulos.xlsx").active
        self.assertEqual(
            [sheet.cell(1, column).value for column in range(1, 8)], VISIBLE
        )
        self.assertEqual(sheet.cell(1, 1).fill.start_color.rgb[-6:], "000000")

    def test_14_clean_clone_commands_are_documented(self):
        # The actual clean-clone test is executed in the delivery shell; this
        # guard only keeps README command paths from drifting silently.
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("scripts/process_csv.py", readme)
        self.assertIn("scripts/export_xlsx.py", readme)

    def test_15_ci_workflow_keeps_python_39(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("3.9", workflow)
        self.assertIn("ubuntu-24.04", workflow)


if __name__ == "__main__":
    unittest.main()
