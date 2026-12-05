
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.db import transaction

from skp.models import Dosen


class Command(BaseCommand):
    help = 'Membuat akun pengguna untuk dosen berdasarkan NIP'

    def handle(self, *args, **options):
        User = get_user_model()

        berhasil = 0
        dilewati = 0
        konflik = 0

        dosen_list = Dosen.objects.filter(
            aktif=True
        ).order_by('nama_lengkap')

        self.stdout.write(
            self.style.NOTICE(
                f"Memeriksa {dosen_list.count()} data dosen aktif..."
            )
        )

        for dosen in dosen_list:

            nip = (dosen.nip or '').strip()

            # Lewati dosen tanpa NIP
            if not nip:
                dilewati += 1
                self.stdout.write(
                    f"Dilewati: {dosen.nama_lengkap} (NIP kosong)"
                )
                continue

            # Lewati jika sudah memiliki akun
            if dosen.user_id:
                dilewati += 1
                self.stdout.write(
                    f"Dilewati: {dosen.nama_lengkap} (akun sudah ada)"
                )
                continue

            # Periksa apakah username sudah digunakan
            if User.objects.filter(username=nip).exists():
                konflik += 1
                self.stdout.write(
                    self.style.WARNING(
                        f"Konflik: Username {nip} sudah digunakan."
                    )
                )
                continue

            try:
                with transaction.atomic():

                    user = User.objects.create_user(
                        username=nip,
                        password='Nusaputraku',
                        first_name=dosen.nama_lengkap[:150]
                    )

                    dosen.user = user
                    dosen.save(update_fields=['user'])

                berhasil += 1

                self.stdout.write(
                    self.style.SUCCESS(
                        f"Berhasil: {dosen.nama_lengkap} ({nip})"
                    )
                )

            except Exception as error:
                konflik += 1
                self.stdout.write(
                    self.style.ERROR(
                        f"Gagal: {dosen.nama_lengkap} - {error}"
                    )
                )

        self.stdout.write("\n========== HASIL PEMBUATAN AKUN ==========")
        self.stdout.write(f"Akun berhasil dibuat : {berhasil}")
        self.stdout.write(f"Data dilewati         : {dilewati}")
        self.stdout.write(f"Konflik/gagal         : {konflik}")
        self.stdout.write("===========================================")
