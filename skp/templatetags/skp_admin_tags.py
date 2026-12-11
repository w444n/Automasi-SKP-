from datetime import date
from types import SimpleNamespace

from django import template
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection

from skp.models import (
    ArsipDokumenDosen,
    Berita,
    DokumenJAD,
    DokumenSKP,
    Dosen,
    KegiatanDosen,
    PejabatPenilaiSKP,
    PengajuanJAD,
    PeriodeSKP,
)

register = template.Library()
User = get_user_model()


@register.simple_tag
def get_skp_admin_summary():
    """
    Mengembalikan seluruh ringkasan statistik dashboard admin (JAD + SKP)
    beserta pejabat penilai aktif dalam 1 query SQL tunggal.
    """
    tables = {
        'dosen': connection.ops.quote_name(Dosen._meta.db_table),
        'periode': connection.ops.quote_name(PeriodeSKP._meta.db_table),
        'kegiatan': connection.ops.quote_name(KegiatanDosen._meta.db_table),
        'pejabat': connection.ops.quote_name(PejabatPenilaiSKP._meta.db_table),
        'dokumen': connection.ops.quote_name(DokumenSKP._meta.db_table),
        'pengajuan_jad': connection.ops.quote_name(PengajuanJAD._meta.db_table),
        'dokumen_jad': connection.ops.quote_name(DokumenJAD._meta.db_table),
        'arsip_dokumen': connection.ops.quote_name(ArsipDokumenDosen._meta.db_table),
        'berita': connection.ops.quote_name(Berita._meta.db_table),
        'user': connection.ops.quote_name(User._meta.db_table),
        'group': connection.ops.quote_name(Group._meta.db_table),
    }

    batas_2_tahun = date.today().replace(year=date.today().year - 2)

    sql = (
        f"SELECT "
        f"(SELECT COUNT(*) FROM {tables['dosen']}), "
        f"(SELECT COUNT(*) FROM {tables['dosen']} WHERE aktif = %s), "
        f"(SELECT COUNT(*) FROM {tables['dosen']} WHERE aktif = %s AND COALESCE(status_dosen_tetap, '') != 'Dosen Tidak Tetap' AND tmt_jabatan_fungsional IS NOT NULL AND tmt_jabatan_fungsional <= %s AND jabatan_fungsional NOT IN ('Profesor/Guru Besar', 'Profesor', 'Guru Besar')), "
        f"(SELECT COUNT(*) FROM {tables['periode']}), "
        f"(SELECT COUNT(*) FROM {tables['kegiatan']}), "
        f"(SELECT COUNT(*) FROM {tables['pejabat']}), "
        f"(SELECT COUNT(*) FROM {tables['dokumen']}), "
        f"(SELECT COUNT(*) FROM {tables['pengajuan_jad']}), "
        f"(SELECT COUNT(*) FROM {tables['pengajuan_jad']} WHERE jalur = 'ASISTEN_AHLI'), "
        f"(SELECT COUNT(*) FROM {tables['dokumen_jad']}), "
        f"(SELECT COUNT(*) FROM {tables['arsip_dokumen']}), "
        f"(SELECT COUNT(*) FROM {tables['berita']} WHERE aktif = %s), "
        f"(SELECT COUNT(*) FROM {tables['user']}), "
        f"(SELECT COUNT(*) FROM {tables['group']}), "
        f"(SELECT nama_lengkap FROM {tables['pejabat']} WHERE aktif = %s LIMIT 1), "
        f"(SELECT jabatan FROM {tables['pejabat']} WHERE aktif = %s LIMIT 1)"
    )

    with connection.cursor() as cursor:
        cursor.execute(sql, [True, True, batas_2_tahun, True, True, True])
        (
            total_dosen,
            dosen_aktif,
            total_siap_naik_jad,
            total_periode,
            total_kegiatan,
            total_pejabat,
            total_dokumen,
            total_pengajuan_jad,
            total_pengajuan_aa,
            total_dokumen_jad,
            total_arsip_pribadi,
            total_berita,
            total_user,
            total_group,
            pejabat_nama,
            pejabat_jabatan,
        ) = cursor.fetchone()

    model_counts = {
        'skp.Dosen': total_dosen,
        'skp.PeriodeSKP': total_periode,
        'skp.KegiatanDosen': total_kegiatan,
        'skp.PejabatPenilaiSKP': total_pejabat,
        'skp.DokumenSKP': total_dokumen,
        'skp.PengajuanJAD': total_pengajuan_jad,
        'skp.DokumenJAD': total_dokumen_jad,
        'skp.ArsipDokumenDosen': total_arsip_pribadi,
        'skp.Berita': total_berita,
        'auth.User': total_user,
        'auth.Group': total_group,
    }

    pejabat_aktif = (
        SimpleNamespace(nama_lengkap=pejabat_nama, jabatan=pejabat_jabatan)
        if pejabat_nama
        else None
    )

    return {
        'total_dosen': total_dosen,
        'dosen_aktif': dosen_aktif,
        'total_siap_naik_jad': total_siap_naik_jad,
        'total_periode': total_periode,
        'total_kegiatan': total_kegiatan,
        'total_pejabat': total_pejabat,
        'total_dokumen': total_dokumen,
        'total_pengajuan_jad': total_pengajuan_jad,
        'total_pengajuan_aa': total_pengajuan_aa,
        'total_dokumen_jad': total_dokumen_jad,
        'total_arsip_pribadi': total_arsip_pribadi,
        'total_arsip_dokumen': total_arsip_pribadi + total_dokumen_jad,
        'total_berita': total_berita,
        'total_user': total_user,
        'pejabat_aktif': pejabat_aktif,
        'model_counts': model_counts,
    }


@register.filter
def get_model_count(model_counts, key):
    """Mengambil jumlah data model berdasarkan kunci 'app_label.ObjectName'."""
    if not isinstance(model_counts, dict):
        return 0
    return model_counts.get(key, 0)
