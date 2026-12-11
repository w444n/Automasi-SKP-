from django.contrib.auth import get_user_model
from django.db.models import Q

from .models import Notifikasi


def get_admin_users():
    """Mengembalikan seluruh akun Admin aktif (is_staff atau is_superuser)."""
    User = get_user_model()
    return list(
        User.objects.filter(is_active=True)
        .filter(Q(is_staff=True) | Q(is_superuser=True))
        .only('id')
        .distinct()
    )


def get_penilai_non_admin_users():
    """Mengembalikan akun Tim Penilai AA non-admin (Dede Sukmawan, Dr. Samsul Pahmi, Dr. Kurniawan)."""
    User = get_user_model()
    return list(
        User.objects.filter(
            is_active=True,
            is_staff=False,
            is_superuser=False,
            data_dosen__aktif=True,
            data_dosen__is_tim_penilai_aa=True,
        )
        .only('id')
        .distinct()
    )


def kirim_notifikasi(users, kategori, judul, pesan='', tautan=''):
    """
    Membuat notifikasi secara efisien (1 bulk_create) untuk satu atau banyak User.
    """
    if users is None:
        return 0
    if not isinstance(users, (list, tuple, set)):
        users = [users]

    seen_ids = set()
    objs = []
    for u in users:
        uid = getattr(u, 'id', None)
        if not uid or uid in seen_ids:
            continue
        if hasattr(u, 'is_active') and not u.is_active:
            continue
        seen_ids.add(uid)
        objs.append(
            Notifikasi(
                penerima_id=uid,
                kategori=kategori,
                judul=(judul or '')[:160],
                pesan=pesan or '',
                tautan=(tautan or '')[:300],
            )
        )

    if not objs:
        return 0
    Notifikasi.objects.bulk_create(objs)
    return len(objs)


def hapus_notifikasi_pengajuan_jad(pengajuan_id):
    """Menghapus otomatis seluruh notifikasi di semua akun yang merujuk ke suatu PengajuanJAD."""
    if not pengajuan_id:
        return 0
    deleted, _ = Notifikasi.objects.filter(
        Q(tautan__startswith=f'/jad/{pengajuan_id}/')
        | Q(tautan__startswith=f'/admin/jad/{pengajuan_id}/')
        | Q(tautan__startswith=f'/jad/panel-aa/{pengajuan_id}/')
    ).delete()
    return deleted


def hapus_notifikasi_periode_skp(periode_id):
    """Menghapus otomatis seluruh notifikasi di semua akun yang merujuk ke suatu PeriodeSKP."""
    if not periode_id:
        return 0
    deleted, _ = Notifikasi.objects.filter(
        Q(tautan__startswith=f'/periode/{periode_id}/')
        | Q(tautan__startswith=f'/admin/skp/periodeskp/{periode_id}/')
    ).delete()
    return deleted


def hapus_notifikasi_dokumen_skp(dokumen_id):
    """Menghapus otomatis seluruh notifikasi yang merujuk ke suatu DokumenSKP."""
    if not dokumen_id:
        return 0
    deleted, _ = Notifikasi.objects.filter(
        Q(tautan__startswith=f'/admin/skp/dokumenskp/{dokumen_id}/')
        | Q(tautan__startswith=f'/dokumen/{dokumen_id}/')
    ).delete()
    return deleted
