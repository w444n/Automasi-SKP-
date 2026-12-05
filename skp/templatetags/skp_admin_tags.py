from django import template
from django.contrib.auth import get_user_model

from skp.models import (
    DokumenSKP,
    Dosen,
    KegiatanDosen,
    PejabatPenilaiSKP,
    PeriodeSKP,
)

register = template.Library()
User = get_user_model()


@register.simple_tag
def get_skp_admin_summary():
    """Mengembalikan ringkasan statistik untuk halaman dashboard admin."""
    from django.contrib.auth.models import Group

    model_counts = {
        'skp.Dosen': Dosen.objects.count(),
        'skp.PeriodeSKP': PeriodeSKP.objects.count(),
        'skp.KegiatanDosen': KegiatanDosen.objects.count(),
        'skp.PejabatPenilaiSKP': PejabatPenilaiSKP.objects.count(),
        'skp.DokumenSKP': DokumenSKP.objects.count(),
        'auth.User': User.objects.count(),
        'auth.Group': Group.objects.count(),
    }

    return {
        'total_dosen': model_counts['skp.Dosen'],
        'dosen_aktif': Dosen.objects.filter(aktif=True).count(),
        'total_periode': model_counts['skp.PeriodeSKP'],
        'total_kegiatan': model_counts['skp.KegiatanDosen'],
        'total_pejabat': model_counts['skp.PejabatPenilaiSKP'],
        'total_dokumen': model_counts['skp.DokumenSKP'],
        'total_user': model_counts['auth.User'],
        'pejabat_aktif': PejabatPenilaiSKP.get_aktif(),
        'model_counts': model_counts,
    }


@register.filter
def get_model_count(model_counts, key):
    """Mengambil jumlah data model berdasarkan kunci 'app_label.ObjectName'."""
    if not isinstance(model_counts, dict):
        return 0
    return model_counts.get(key, 0)
