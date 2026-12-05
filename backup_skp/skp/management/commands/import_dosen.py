
from pathlib import Path

import openpyxl

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from skp.models import Dosen


class Command(BaseCommand):
    help = "Import database dosen dari file Excel"

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            default="data/Master_Dosen_Semua_2026-11-03.xlsx",
            help="Lokasi file Excel"
        )

    def handle(self, *args, **options):
        file_path = Path(options["file"])

        if not file_path.is_absolute():
            file_path = Path.cwd() / file_path

        if not file_path.exists():
            raise CommandError(
                f"File tidak ditemukan: {file_path}"
            )

        try:
            workbook = openpyxl.load_workbook(
                file_path,
                data_only=True,
                read_only=True
            )
        except Exception as error:
            raise CommandError(
                f"Gagal membuka Excel: {error}"
            )

        if "Master Dosen" not in workbook.sheetnames:
            raise CommandError(
                'Sheet "Master Dosen" tidak ditemukan.'
            )

        sheet = workbook["Master Dosen"]

        headers = [
            str(cell.value).strip()
            if cell.value is not None else ""
            for cell in sheet[6]
        ]

        required = [
            "Nama Lengkap & Gelar",
            "NIP",
            "NIDN",
            "NUPTK",
            "Email",
            "Kode Prodi",
            "Homebase Program Studi",
        ]

        missing = [h for h in required if h not in headers]

        if missing:
            raise CommandError(
                f"Kolom tidak ditemukan: {missing}"
            )

        columns = {
            name: headers.index(name)
            for name in required
        }

        def clean(value):
            if value is None:
                return None

            # Menjaga format angka jika Excel menyimpan
            # identitas sebagai numeric.
            if isinstance(value, float) and value.is_integer():
                value = int(value)

            value = str(value).strip()

            return value if value else None

        created = 0
        updated = 0
        skipped = 0
        errors = []

        try:
            with transaction.atomic():

                for row_number, row in enumerate(
                    sheet.iter_rows(
                        min_row=7,
                        values_only=True
                    ),
                    start=7
                ):

                    nama = clean(
                        row[columns["Nama Lengkap & Gelar"]]
                    )

                    if (
                        not nama
                        or "dosen belum ditentukan" in nama.lower()
                    ):
                        skipped += 1
                        continue

                    nip = clean(row[columns["NIP"]])
                    nidn = clean(row[columns["NIDN"]])
                    nuptk = clean(row[columns["NUPTK"]])

                    email = clean(row[columns["Email"]])
                    kode_prodi = clean(
                        row[columns["Kode Prodi"]]
                    )
                    homebase = clean(
                        row[columns["Homebase Program Studi"]]
                    )

                    if not any([nip, nidn, nuptk]):
                        skipped += 1
                        continue

                    # Mencari data berdasarkan identitas
                    matches = {}

                    for field, value in [
                        ("nidn", nidn),
                        ("nuptk", nuptk),
                        ("nip", nip),
                    ]:
                        if value:
                            found = Dosen.objects.filter(
                                **{field: value}
                            ).first()

                            if found:
                                matches[found.pk] = found

                    # Jika identitas mengarah ke dua dosen
                    # berbeda, hentikan import agar tidak salah
                    # menggabungkan data.
                    if len(matches) > 1:
                        raise ValueError(
                            f"Konflik identitas pada baris "
                            f"{row_number}: {nama}"
                        )

                    data = {
                        "nama_lengkap": nama,
                        "nip": nip,
                        "nidn": nidn,
                        "nuptk": nuptk,
                        "email": email,
                        "kode_prodi": kode_prodi,
                        "homebase_prodi": homebase,
                    }

                    if matches:
                        dosen = next(iter(matches.values()))

                        for field, value in data.items():
                            setattr(dosen, field, value)

                        # Pangkat dan jabatan tidak ditimpa
                        dosen.save()
                        updated += 1

                    else:
                        Dosen.objects.create(**data)
                        created += 1

        except Exception as error:
            raise CommandError(
                f"Import dibatalkan: {error}"
            )

        finally:
            workbook.close()

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                "IMPORT DATABASE DOSEN BERHASIL"
            )
        )

        self.stdout.write(f"Data baru       : {created}")
        self.stdout.write(f"Data diperbarui : {updated}")
        self.stdout.write(f"Data dilewati   : {skipped}")
        self.stdout.write(
            f"Total database  : {Dosen.objects.count()}"
        )
