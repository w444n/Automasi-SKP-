from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from skp.models import DEFAULT_DOSEN_PASSWORD, Dosen

User = get_user_model()

EXCLUDED_USERNAMES = {'admin', 'yuswan'}


class Command(BaseCommand):
    help = (
        'Reset password seluruh akun pengguna menjadi "Nusaputraku" '
        'kecuali akun admin dan Yuswan, serta mengaktifkan pemberitahuan ganti password pada dosen.'
    )

    def handle(self, *args, **options):
        skipped = []
        reset_users = 0
        updated_dosen_flags = 0

        with transaction.atomic():
            users_to_update = []
            for user in User.objects.all().order_by('id'):
                uname_lower = (user.username or '').strip().lower()
                if uname_lower in EXCLUDED_USERNAMES:
                    skipped.append(user.username)
                    continue
                user.set_password(DEFAULT_DOSEN_PASSWORD)
                users_to_update.append(user)

            if users_to_update:
                User.objects.bulk_update(users_to_update, ['password'], batch_size=200)
            reset_users = len(users_to_update)

            excluded_ids = list(
                User.objects.filter(username__iregex=r'^(admin|yuswan)$').values_list('id', flat=True)
            )
            updated_dosen_flags = (
                Dosen.objects.exclude(user_id__in=excluded_ids)
                .filter(user__isnull=False)
                .update(wajib_ganti_password=True)
            )

        self.stdout.write(
            self.style.SUCCESS(
                f'Selesai! {reset_users} akun berhasil direset ke "{DEFAULT_DOSEN_PASSWORD}", '
                f'{updated_dosen_flags} profil dosen ditandai pemberitahuan ganti password aktif. '
                f'Akun dikecualikan (tetap utuh): {", ".join(skipped) or "-"}'
            )
        )
