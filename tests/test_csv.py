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


def write_json(path, records):
    path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")


class ClinicFinderTestCase(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def read_rows(self, path):
        parsed = dd.read_csv_file(path)
        rows = [
            {header: row[index] for index, header in enumerate(parsed.headers)}
            for row in parsed.rows
        ]
        return parsed, rows


class CreateCsvTests(ClinicFinderTestCase):
    def test_create_writes_utf8_bom_crlf_and_standard_header(self):
        input_path = self.tmp / "records.json"
        output_path = self.tmp / "clinicas_recife.csv"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica São João",
                    cidade="Recife",
                    estado="PE",
                    endereco="Rua das Flores, 123",
                )
            ],
        )

        summary = pc.create_csv(input_path, output_path)

        self.assertTrue(summary["ok"])
        raw = output_path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"\r\n", raw)
        parsed = dd.read_csv_file(output_path)
        self.assertEqual(parsed.headers, dd.DEFAULT_COLUMNS)
        self.assertEqual(parsed.delimiter, ",")
        self.assertEqual(parsed.rows[0][0], "Clínica São João")

    def test_create_default_model_has_compact_columns(self):
        input_path = self.tmp / "records.json"
        output_path = self.tmp / "clinicas.csv"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Modelo",
                    telefone="(81) 3333-4444",
                    whatsapp_confirmado="sim",
                    whatsapp="https://wa.me/558133334444",
                    email="contato@modelo.example",
                    url_fonte="https://fonte.example/modelo",
                    instagram="https://instagram.com/modelo",
                    linkedin="https://linkedin.com/company/modelo",
                )
            ],
        )

        summary = pc.create_csv(input_path, output_path)

        self.assertEqual(summary["columns"], dd.VISIBLE_COLUMNS)
        parsed, rows = self.read_rows(output_path)
        self.assertEqual(parsed.headers, dd.VISIBLE_COLUMNS)
        self.assertEqual(rows[0]["clinica"], "Clínica Modelo")
        _, master_rows = self.read_rows(summary["master"])
        self.assertEqual(master_rows[0]["whatsapp_confirmado"], "sim")
        self.assertEqual(rows[0]["fonte"], "https://fonte.example/modelo")
        self.assertEqual(rows[0]["instagram"], "https://instagram.com/modelo")
        self.assertEqual(
            rows[0]["linkedin"], "https://linkedin.com/company/modelo"
        )

    def test_create_accepts_output_aliases_in_json(self):
        input_path = self.tmp / "records.json"
        output_path = self.tmp / "clinicas.csv"
        write_json(
            input_path,
            [
                {
                    "clinica": "Clínica Aliases",
                    "telefone": "(81) 3333-4444",
                    "email": "contato@aliases.example",
                    "fonte": "https://fonte.example/aliases",
                    "instagram": "https://instagram.com/aliases",
                    "linkedin": "https://linkedin.com/company/aliases",
                    "whatsapp_confirmado": "sim",
                    "whatsapp": "https://wa.me/558133334444",
                }
            ],
        )

        summary = pc.create_csv(input_path, output_path)

        parsed, rows = self.read_rows(output_path)
        self.assertEqual(parsed.headers, dd.VISIBLE_COLUMNS)
        self.assertEqual(rows[0]["clinica"], "Clínica Aliases")
        self.assertEqual(rows[0]["fonte"], "https://fonte.example/aliases")
        self.assertEqual(
            rows[0]["instagram"], "https://instagram.com/aliases"
        )
        _, master_rows = self.read_rows(summary["master"])
        self.assertEqual(master_rows[0]["whatsapp_confirmado"], "sim")

    def test_special_characters_roundtrip(self):
        input_path = self.tmp / "records.json"
        output_path = self.tmp / "clinicas.csv"
        name = 'Clínica "São João", Ltda'
        address = "Rua das Flores, 123\nBoa Viagem"
        write_json(
            input_path,
            [make_record(nome_clinica=name, endereco=address, cidade="Recife")],
        )

        pc.create_csv(input_path, output_path, full=True)
        parsed = dd.read_csv_file(output_path)

        self.assertEqual(parsed.headers, dd.MASTER_COLUMNS)
        self.assertEqual(parsed.rows[0][0], name)
        self.assertEqual(parsed.rows[0][7], address)

    def test_create_deduplicates_exact_duplicates(self):
        input_path = self.tmp / "records.json"
        output_path = self.tmp / "clinicas.csv"
        duplicate = make_record(
            nome_clinica="Clínica Alfa",
            cidade="Recife",
            telefone="(81) 3333-4444",
            url_fonte="https://fonte.example/alfa",
        )
        write_json(
            input_path,
            [duplicate, dict(duplicate), make_record(
                nome_clinica="Clínica Beta",
                cidade="Recife",
                telefone="(81) 4444-5555",
            )],
        )

        summary = pc.create_csv(input_path, output_path)

        self.assertEqual(summary["records_written"], 2)
        self.assertEqual(summary["exact_duplicates_removed"], 1)

    def test_suspected_duplicates_are_kept(self):
        input_path = self.tmp / "records.json"
        output_path = self.tmp / "clinicas.csv"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Alfa",
                    cidade="Recife",
                    endereco="Rua A, 1",
                    telefone="(81) 3333-4444",
                ),
                make_record(
                    nome_clinica="Clínica Alfa",
                    cidade="Recife",
                    endereco="Rua B, 2",
                    telefone="(81) 4444-5555",
                ),
            ],
        )

        summary = pc.create_csv(input_path, output_path)

        self.assertEqual(summary["records_written"], 2)
        self.assertEqual(summary["suspected_duplicates_kept"], 1)

    def test_create_from_csv_input_maps_aliases(self):
        input_path = self.tmp / "entrada.csv"
        output_path = self.tmp / "saida.csv"
        input_path.write_bytes(
            "Nome;Cidade;Telefone\nClínica Alfa;Recife;(81) 3333-4444\n".encode(
                "utf-8-sig"
            )
        )

        pc.create_csv(input_path, output_path, full=True)
        _, rows = self.read_rows(output_path)

        self.assertEqual(rows[0]["clinica"], "Clínica Alfa")
        self.assertEqual(rows[0]["cidade"], "Recife")
        self.assertEqual(rows[0]["telefone"], "(81) 3333-4444")

    def test_create_empty_list_does_not_create_csv(self):
        input_path = self.tmp / "vazio.json"
        output_path = self.tmp / "vazio.csv"
        write_json(input_path, [])

        with self.assertRaises(dd.ClinicFinderError) as context:
            pc.create_csv(input_path, output_path)

        self.assertIn("Nenhum registro", str(context.exception))
        self.assertFalse(output_path.exists())

    def test_create_refuses_to_overwrite_existing_output(self):
        input_path = self.tmp / "records.json"
        output_path = self.tmp / "clinicas.csv"
        output_path.write_text("existente", encoding="utf-8")
        write_json(input_path, [make_record(nome_clinica="Clínica Alfa")])

        with self.assertRaises(dd.ClinicFinderError):
            pc.create_csv(input_path, output_path)

        self.assertEqual(output_path.read_text(encoding="utf-8"), "existente")


class MergeCsvTests(ClinicFinderTestCase):
    def write_existing(self, rows, headers=None, delimiter=",", newline="\r\n"):
        path = self.tmp / "clinicas_existentes.csv"
        headers = headers or dd.STANDARD_COLUMNS
        dd.write_csv_file(
            path, headers, rows, delimiter=delimiter, newline=newline
        )
        return path

    def test_merge_preserves_existing_rows_and_writes_copy(self):
        existing = self.write_existing(
            [
                [
                    "Clínica Antiga",
                    "Clínica médica",
                    "Rua Velha, 10",
                    "Centro",
                    "Recife",
                    "PE",
                    "Brasil",
                    "(81) 3333-4444",
                    "",
                    "",
                    "https://antiga.example",
                    "https://fonte.example/antiga",
                ],
                [
                    "Clínica Segunda",
                    "Odontologia",
                    "Rua Velha, 20",
                    "Centro",
                    "Recife",
                    "PE",
                    "Brasil",
                    "(81) 4444-5555",
                    "",
                    "",
                    "https://segunda.example",
                    "https://fonte.example/segunda",
                ],
            ]
        )
        original_bytes = existing.read_bytes()
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Nova",
                    cidade="Recife",
                    telefone="(81) 5555-6666",
                )
            ],
        )

        summary = pc.merge_csv(input_path, existing)

        expected_output = self.tmp / "clinicas_existentes_atualizado.csv"
        self.assertEqual(summary["output"], str(expected_output))
        self.assertEqual(summary["added"], 1)
        self.assertEqual(existing.read_bytes(), original_bytes)
        parsed = dd.read_csv_file(expected_output)
        self.assertEqual(len(parsed.rows), 3)
        self.assertEqual(parsed.rows[0][0], "Clínica Antiga")
        self.assertEqual(parsed.rows[1][0], "Clínica Segunda")
        self.assertEqual(parsed.rows[2][0], "Clínica Nova")

    def test_merge_into_compact_model(self):
        existing = self.write_existing(
            [
                [
                    "Clínica Antiga",
                    "(81) 3333-4444",
                    "antiga@exemplo.example",
                    "https://fonte.example/antiga",
                    "",
                    "",
                    "",
                ]
            ],
            headers=dd.VISIBLE_COLUMNS,
        )
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Nova",
                    telefone="(81) 4444-5555",
                    email="nova@exemplo.example",
                    url_fonte="https://fonte.example/nova",
                    instagram="https://instagram.com/nova",
                    linkedin="https://linkedin.com/company/nova",
                    whatsapp_confirmado="sim",
                    whatsapp="https://wa.me/558144445555",
                    endereco="Rua Nova, 10",
                )
            ],
        )

        summary = pc.merge_csv(input_path, existing)

        parsed, rows = self.read_rows(Path(summary["output"]))
        self.assertEqual(parsed.headers, dd.VISIBLE_COLUMNS)
        self.assertEqual(parsed.rows[0][0], "Clínica Antiga")
        self.assertEqual(rows[1]["clinica"], "Clínica Nova")
        self.assertEqual(rows[1]["fonte"], "https://fonte.example/nova")
        self.assertEqual(
            rows[1]["instagram"], "https://instagram.com/nova"
        )
        self.assertEqual(
            rows[1]["linkedin"], "https://linkedin.com/company/nova"
        )
        _, master_rows = self.read_rows(summary["master_output"])
        self.assertEqual(master_rows[1]["whatsapp_confirmado"], "sim")
        self.assertEqual(master_rows[1]["endereco"], "Rua Nova, 10")

    def test_merge_adds_only_compact_columns(self):
        existing = self.write_existing(
            [
                [
                    "Clínica Antiga",
                    "(81) 3333-4444",
                    "antiga@exemplo.example",
                    "https://fonte.example/antiga",
                    "",
                    "",
                ]
            ],
            headers=[
                "clinica",
                "telefone",
                "email",
                "fonte",
                "instagram",
                "linkedin",
            ],
        )
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Nova",
                    telefone="(81) 4444-5555",
                    email="nova@exemplo.example",
                    url_fonte="https://fonte.example/nova",
                    instagram="https://instagram.com/nova",
                    linkedin="https://linkedin.com/company/nova",
                    whatsapp_confirmado="sim",
                    whatsapp="https://wa.me/558144445555",
                    endereco="Rua A, 1",
                    cidade="Recife",
                    estado="PE",
                    pais="Brasil",
                )
            ],
        )

        summary = pc.merge_csv(
            input_path, existing, add_compact_columns=True
        )

        parsed, rows = self.read_rows(Path(summary["output"]))
        self.assertEqual(
            parsed.headers,
            [
                "clinica",
                "telefone",
                "email",
                "fonte",
                "instagram",
                "linkedin",
            ],
        )
        self.assertEqual(summary["added_columns"], [])
        self.assertNotIn("especialidade", parsed.headers)
        self.assertNotIn("whatsapp_confirmado", parsed.headers)
        _, master_rows = self.read_rows(summary["master_output"])
        self.assertEqual(master_rows[1]["whatsapp_confirmado"], "sim")
        self.assertEqual(master_rows[1]["endereco"], "Rua A, 1")

    def test_merge_twice_is_idempotent(self):
        existing = self.write_existing(
            [
                [
                    "Clínica Antiga",
                    "(81) 3333-4444",
                    "antiga@exemplo.example",
                    "https://fonte.example/antiga",
                    "",
                    "",
                    "manter observacao",
                ]
            ],
            headers=[
                "clinica",
                "telefone",
                "email",
                "fonte",
                "instagram",
                "linkedin",
                "observacao",
            ],
        )
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Nova",
                    telefone="(81) 4444-5555",
                    email="nova@exemplo.example",
                    url_fonte="https://fonte.example/nova",
                    endereco="Rua Nova, 10",
                    whatsapp_confirmado="sim",
                )
            ],
        )

        first = pc.merge_csv(
            input_path, existing, add_compact_columns=True
        )
        second = pc.merge_csv(
            input_path,
            Path(first["output"]),
            add_compact_columns=True,
        )

        self.assertEqual(first["added"], 1)
        self.assertEqual(second["added"], 0)
        self.assertEqual(second["skipped_exact_duplicates"], 1)
        self.assertEqual(second["final_records"], 2)
        _, rows = self.read_rows(Path(second["output"]))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["observacao"], "manter observacao")

    def test_compact_merge_same_source_without_address_is_not_readded(self):
        existing = self.write_existing(
            [
                [
                    "Clínica Alfa",
                    "(81) 3333-4444",
                    "alfa@exemplo.example",
                    "https://fonte.example/alfa",
                    "",
                    "",
                ]
            ],
            headers=[
                "clinica",
                "telefone",
                "email",
                "fonte",
                "instagram",
                "linkedin",
            ],
        )
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Alfa",
                    telefone="(81) 3333-4444",
                    endereco="Rua B, 2",
                    url_fonte="https://fonte.example/alfa",
                    whatsapp_confirmado="sim",
                )
            ],
        )

        summary = pc.merge_csv(
            input_path, existing, add_compact_columns=True
        )

        self.assertEqual(summary["added"], 0)
        self.assertEqual(summary["skipped_exact_duplicates"], 1)
        self.assertEqual(summary["final_records"], 1)

    def test_compact_merge_weak_source_is_skipped_as_suspect(self):
        existing = self.write_existing(
            [
                [
                    "Clínica Alfa",
                    "(81) 3333-4444",
                    "alfa@exemplo.example",
                    "https://fonte.example/alfa",
                    "",
                    "",
                ]
            ],
            headers=[
                "clinica",
                "telefone",
                "email",
                "fonte",
                "instagram",
                "linkedin",
            ],
        )
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Alfa",
                    telefone="(81) 3333-4444",
                    endereco="Rua B, 2",
                    url_fonte="https://fonte.example/beta",
                    whatsapp_confirmado="sim",
                )
            ],
        )

        summary = pc.merge_csv(
            input_path, existing, add_compact_columns=True
        )

        self.assertEqual(summary["added"], 0)
        self.assertEqual(summary["final_records"], 1)
        self.assertGreaterEqual(summary["suspected_duplicates_kept"], 1)
        self.assertIn(
            "fonte", summary["suspected_duplicates"][0]["motivo"]
        )

    def test_merge_rejects_both_column_expansion_modes(self):
        existing = self.write_existing(
            [["Clínica Antiga", "", "", "", "", ""]],
            headers=[
                "clinica",
                "telefone",
                "email",
                "fonte",
                "instagram",
                "linkedin",
            ],
        )
        input_path = self.tmp / "novos.json"
        write_json(input_path, [make_record(nome_clinica="Clínica Nova")])

        summary = pc.merge_csv(
            input_path,
            existing,
            add_missing_columns=True,
            add_compact_columns=True,
        )
        self.assertEqual(summary["added_columns"], [])
        self.assertEqual(
            summary["output_columns"],
            [
                "clinica",
                "telefone",
                "email",
                "fonte",
                "instagram",
                "linkedin",
            ],
        )

    def test_merge_maps_custom_headers_and_preserves_semicolon(self):
        headers = [
            "Nome da Clínica",
            "Especialidade",
            "Endereço",
            "Bairro",
            "Cidade",
            "UF",
            "País",
            "Telefone",
            "WhatsApp",
            "E-mail",
            "Website",
            "Fonte",
        ]
        existing = self.write_existing(
            [
                [
                    "Clínica Antiga",
                    "Clínica médica",
                    "Rua Velha, 10",
                    "Centro",
                    "Recife",
                    "PE",
                    "Brasil",
                    "(81) 3333-4444",
                    "",
                    "",
                    "",
                    "",
                ]
            ],
            headers=headers,
            delimiter=";",
        )
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Nova",
                    especialidade="Dermatologia",
                    endereco="Rua Nova, 30",
                    bairro="Boa Viagem",
                    cidade="Recife",
                    estado="PE",
                    pais="Brasil",
                    telefone="(81) 99999-8888",
                    whatsapp="(81) 98888-7777",
                    email="contato@nova.example",
                    site="https://nova.example",
                    url_fonte="https://fonte.example/nova",
                )
            ],
        )

        summary = pc.merge_csv(input_path, existing)

        parsed, rows = self.read_rows(Path(summary["output"]))
        self.assertEqual(parsed.delimiter, ";")
        self.assertEqual(parsed.headers, headers)
        self.assertEqual(rows[1]["Nome da Clínica"], "Clínica Nova")
        self.assertEqual(rows[1]["Especialidade"], "Dermatologia")
        self.assertEqual(rows[1]["Telefone"], "(81) 99999-8888")
        self.assertEqual(rows[1]["WhatsApp"], "(81) 98888-7777")
        self.assertEqual(rows[1]["UF"], "PE")
        self.assertEqual(rows[1]["Fonte"], "https://fonte.example/nova")

    def test_merge_skips_exact_duplicate_and_keeps_branch(self):
        existing = self.write_existing(
            [
                [
                    "Clínica Alfa",
                    "",
                    "Rua A, 1",
                    "",
                    "Recife",
                    "PE",
                    "Brasil",
                    "(81) 3333-4444",
                    "",
                    "",
                    "",
                    "",
                ]
            ]
        )
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Alfa",
                    cidade="Recife",
                    endereco="Rua A, 1",
                    telefone="(81) 3333-4444",
                ),
                make_record(
                    nome_clinica="Clínica Alfa",
                    cidade="Recife",
                    endereco="Rua B, 2",
                    telefone="(81) 4444-5555",
                ),
            ],
        )

        summary = pc.merge_csv(input_path, existing)

        self.assertEqual(summary["added"], 1)
        self.assertEqual(summary["skipped_exact_duplicates"], 1)
        self.assertEqual(summary["suspected_duplicates_kept"], 1)
        parsed = dd.read_csv_file(Path(summary["output"]))
        self.assertEqual(len(parsed.rows), 2)

    def test_merge_unknown_headers_requires_mapping(self):
        existing = self.write_existing(
            [["Clínica Antiga", "Recife"]], headers=["Foo", "Bar"]
        )
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [make_record(nome_clinica="Clínica Nova", cidade="Recife")],
        )

        with self.assertRaises(dd.ColumnMappingError):
            pc.merge_csv(input_path, existing)

        summary = pc.merge_csv(
            input_path,
            existing,
            column_maps={"nome_clinica": "Foo", "cidade": "Bar"},
        )
        self.assertEqual(summary["added"], 1)
        parsed = dd.read_csv_file(Path(summary["output"]))
        self.assertEqual(parsed.headers, ["Foo", "Bar"])
        self.assertEqual(parsed.rows[1][0], "Clínica Nova")

    def test_merge_add_missing_columns(self):
        existing = self.write_existing(
            [["Clínica Antiga", "Recife"]],
            headers=["nome_clinica", "cidade"],
        )
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Nova",
                    cidade="Recife",
                    telefone="(81) 3333-4444",
                )
            ],
        )

        summary = pc.merge_csv(
            input_path, existing, add_missing_columns=True
        )

        self.assertEqual(summary["added_columns"], [])
        parsed, rows = self.read_rows(Path(summary["output"]))
        self.assertNotIn("telefone", parsed.headers)
        self.assertEqual(rows[1]["nome_clinica"], "Clínica Nova")
        _, master_rows = self.read_rows(summary["master_output"])
        self.assertEqual(master_rows[1]["telefone"], "(81) 3333-4444")

    def test_merge_refuses_overwrite_without_force_and_backs_up_with_force(self):
        existing = self.write_existing(
            [
                [
                    "Clínica Antiga",
                    "",
                    "",
                    "",
                    "Recife",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                ]
            ]
        )
        original_bytes = existing.read_bytes()
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [make_record(nome_clinica="Clínica Nova", cidade="Recife")],
        )

        with self.assertRaises(dd.ClinicFinderError):
            pc.merge_csv(input_path, existing, output_path=existing)

        summary = pc.merge_csv(
            input_path, existing, output_path=existing, force=True
        )
        backup = Path(str(existing) + ".bak")
        self.assertTrue(backup.exists())
        self.assertEqual(backup.read_bytes(), original_bytes)
        parsed = dd.read_csv_file(existing)
        self.assertEqual(len(parsed.rows), 2)
        self.assertEqual(summary["added"], 1)

    def test_merge_refuses_existing_output_and_force_backs_it_up(self):
        existing = self.write_existing(
            [["Clínica Antiga", "", "", "", "Recife", "", "", "", "", "", "", ""]]
        )
        output = self.tmp / "out.csv"
        output.write_text("conteudo antigo", encoding="utf-8")
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [make_record(nome_clinica="Clínica Nova", cidade="Recife")],
        )

        with self.assertRaises(dd.ClinicFinderError):
            pc.merge_csv(input_path, existing, output_path=output)

        summary = pc.merge_csv(
            input_path, existing, output_path=output, force=True
        )
        backup = Path(str(output) + ".bak")
        self.assertEqual(backup.read_text(encoding="utf-8"), "conteudo antigo")
        self.assertEqual(summary["added"], 1)
        parsed = dd.read_csv_file(output)
        self.assertEqual(len(parsed.rows), 2)

    def test_merge_dry_run_writes_nothing(self):
        existing = self.write_existing(
            [["Clínica Antiga", "", "", "", "Recife", "", "", "", "", "", "", ""]]
        )
        input_path = self.tmp / "novos.json"
        write_json(
            input_path,
            [make_record(nome_clinica="Clínica Nova", cidade="Recife")],
        )

        summary = pc.merge_csv(input_path, existing, dry_run=True)

        self.assertTrue(summary["dry_run"])
        self.assertFalse(
            (self.tmp / "clinicas_existentes_atualizado.csv").exists()
        )

    def test_report_is_written(self):
        existing = self.write_existing(
            [
                [
                    "Clínica Alfa",
                    "",
                    "Rua A, 1",
                    "",
                    "Recife",
                    "",
                    "",
                    "(81) 3333-4444",
                    "",
                    "",
                    "",
                    "",
                ]
            ]
        )
        input_path = self.tmp / "novos.json"
        report_path = self.tmp / "relatorio.csv"
        write_json(
            input_path,
            [
                make_record(
                    nome_clinica="Clínica Alfa",
                    cidade="Recife",
                    endereco="Rua A, 1",
                    telefone="(81) 3333-4444",
                )
            ],
        )

        pc.merge_csv(input_path, existing, report_path=report_path)

        parsed = dd.read_csv_file(report_path)
        self.assertEqual(parsed.headers, dd.REPORT_HEADERS)
        self.assertEqual(parsed.rows[0][0], "exato")


class DeduplicateTests(ClinicFinderTestCase):
    def test_normalization_helpers(self):
        self.assertEqual(
            dd.normalize_phone("+55 (81) 99999-8888"), "81999998888"
        )
        self.assertEqual(dd.normalize_phone("081 3333-4444"), "8133334444")
        self.assertEqual(
            dd.normalize_name("Clínica São João LTDA"), "clinica sao joao"
        )
        self.assertEqual(
            dd.normalize_name("Clínica Me Cura"), "clinica me cura"
        )
        self.assertEqual(
            dd.normalize_address("Av. Beira Mar, 500 - CEP 51020-000"),
            "avenida beira mar 500",
        )
        self.assertEqual(
            dd.normalize_site("https://www.Exemplo.com.br/"), "exemplo.com.br"
        )

    def test_deduplicate_preserves_extra_columns(self):
        path = self.tmp / "clinicas.csv"
        headers = [
            "clinica",
            "telefone",
            "endereco",
            "cidade",
            "estado",
            "pais",
            "fonte",
            "observacao",
        ]
        first = [
            "Clínica X",
            "(81) 3333-4444",
            "Rua A, 1",
            "Recife",
            "PE",
            "Brasil",
            "https://fonte.example/1",
            "manter",
        ]
        second = list(first)
        second[6] = "https://fonte.example/2"
        second[7] = "duplicada"
        dd.write_csv_file(path, headers, [first, second])

        summary = dd.deduplicate_csv_file(path)
        output = self.tmp / "clinicas_deduplicado.csv"
        parsed = dd.read_csv_file(output)

        self.assertEqual(summary["unique_records"], 1)
        self.assertEqual(summary["exact_duplicates_removed"], 1)
        self.assertEqual(parsed.headers, headers)
        self.assertEqual(len(parsed.rows), 1)
        self.assertEqual(parsed.rows[0][-1], "manter")

    def test_deduplicate_refuses_overwrite_without_force(self):
        path = self.tmp / "clinicas.csv"
        dd.write_csv_file(
            path,
            dd.STANDARD_COLUMNS,
            [["Clínica X", "", "", "", "Recife", "", "", "", "", "", "", ""]],
        )

        with self.assertRaises(dd.ClinicFinderError):
            dd.deduplicate_csv_file(path, output_path=path)


class CsvEdgeCaseTests(ClinicFinderTestCase):
    def test_reads_cp1252_file(self):
        path = self.tmp / "clinicas.csv"
        path.write_bytes(
            "nome_clinica,cidade\r\nClínica São João,Recife\r\n".encode(
                "cp1252"
            )
        )

        parsed = dd.read_csv_file(path)

        self.assertEqual(parsed.encoding, "cp1252")
        self.assertEqual(parsed.rows[0][0], "Clínica São João")

    def test_inspect_reports_mapping_and_missing_columns(self):
        path = self.tmp / "clinicas.csv"
        dd.write_csv_file(
            path,
            ["Nome", "Cidade", "Observação"],
            [["Clínica X", "Recife", "ok"]],
        )

        info = pc.inspect_csv(path)

        self.assertEqual(info["detected_mapping"]["nome_clinica"], "Nome")
        self.assertEqual(info["detected_mapping"]["cidade"], "Cidade")
        self.assertIn("telefone", info["missing_standard_columns"])
        self.assertEqual(
            info["detected_mapping"]["observacao"], "Observação"
        )
        self.assertEqual(info["unmapped_headers"], [])

    def test_extra_cells_raise_a_clear_error(self):
        path = self.tmp / "ragged.csv"
        path.write_text(
            "clinica,cidade\nClinica X,Recife,EXTRA\n",
            encoding="utf-8",
        )

        with self.assertRaises(dd.CsvFormatError) as context:
            dd.read_csv_file(path)

        message = str(context.exception)
        self.assertIn("Linha 2", message)
        self.assertIn("células extras", message)

    def test_extra_empty_cells_are_trimmed(self):
        path = self.tmp / "trailing.csv"
        path.write_text(
            "clinica,cidade\nClinica X,Recife,,\n",
            encoding="utf-8",
        )

        parsed = dd.read_csv_file(path)

        self.assertEqual(parsed.rows[0], ["Clinica X", "Recife"])

    def test_extra_cells_raise_in_create_flow(self):
        input_path = self.tmp / "ragged.csv"
        output_path = self.tmp / "saida.csv"
        input_path.write_text(
            "clinica,cidade\nClinica X,Recife,EXTRA\n",
            encoding="utf-8",
        )

        with self.assertRaises(dd.CsvFormatError):
            pc.create_csv(input_path, output_path)
        self.assertFalse(output_path.exists())

    def test_fewer_cells_are_padded(self):
        path = self.tmp / "curta.csv"
        path.write_text(
            "clinica,cidade\nClinica X\n",
            encoding="utf-8",
        )

        parsed = dd.read_csv_file(path)

        self.assertEqual(parsed.rows[0], ["Clinica X", ""])
        self.assertEqual(parsed.ragged_rows, 1)

    def test_csv_guards_formulas_but_keeps_valid_phone_plus(self):
        path = self.tmp / "formulas.csv"
        dd.write_csv_file(
            path,
            ["clinica", "telefone"],
            [
                ["=1+1", "+55 (81) 99999-8888"],
                ["-abc", "+SUM(A1)"],
                ["@SUM(1,1)", "+5511999998888"],
            ],
        )

        text = path.read_text(encoding="utf-8-sig")
        self.assertIn("'=1+1", text)
        self.assertIn("'-abc", text)
        self.assertIn("'@SUM(1,1)", text)
        self.assertIn("'+SUM(A1)", text)
        self.assertNotIn("'+55", text)
        self.assertIn("+55 (81) 99999-8888", text)
        self.assertIn("+5511999998888", text)

    def test_parse_column_maps_accepts_output_alias_and_rejects_duplicates(self):
        self.assertEqual(
            pc.parse_column_maps(["clinica=Nome"]),
            {"nome_clinica": "Nome"},
        )
        with self.assertRaises(dd.ClinicFinderError):
            pc.parse_column_maps(["clinica=Nome", "fonte=Nome"])


if __name__ == "__main__":
    unittest.main()
