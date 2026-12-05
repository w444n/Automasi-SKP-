from django.core.management.base import BaseCommand
from django.db import transaction

from skp.models import Dosen


class Command(BaseCommand):
    help = (
        'Menerapkan password awal default hanya untuk akun dosen '
        'yang masih berstatus wajib_ganti_password=True.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Menampilkan jumlah akun yang akan diperbarui tanpa mengubah database.',
        )

    def handle(self, *args, **options):
        target_qs = (
            Dosen.objects.select_related('user')
            .filter(wajib_ganti_password=True, user__isnull=False)
            .order_by('id')
        )
        sudah_ganti_count = Dosen.objects.filter(wajib_ganti_password=False).count()
        total_dosen = Dosen.objects.count()
        target_count = target_qs.count()

        self.stdout.write(f'Total dosen di database          : {total_dosen}')
        self.stdout.write(f'Dosen wajib_ganti_password=True  : {target_count}')
        self.stdout.write(f'Dosen wajib_ganti_password=False : {sudah_ganti_count} (tidak disentuh)')

        if options['dry_run']:
            self.stdout.write(self.style.WARNING('Mode dry-run: tidak ada perubahan dilakukan.'))
            return

        updated = 0
        with transaction.atomic():
            for dosen in target_qs:
                user = dosen.user
                if user.is_superuser:
                    continue
                user.set_password('Nusaputraku')
                user.save(update_fields=['password'])
                updated += 1

        self.stdout.write(
            self.style.SUCCESS(f'Berhasil memperbarui password awal untuk {updated} akun dosen.')
        )
