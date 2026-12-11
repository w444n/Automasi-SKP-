from functools import lru_cache
from importlib import import_module
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import (
    BACKEND_SESSION_KEY,
    HASH_SESSION_KEY,
    SESSION_KEY,
    authenticate,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import connection
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .context_processors import IMPERSONATE_SESSION_KEY
from .docx_generator import generate_skp_docx
from .forms import (
    ArsipDokumenDosenForm,
    GantiPasswordForm,
    KegiatanDosenForm,
    LoginDosenForm,
    ProfilDosenForm,
)
from .notifications import get_admin_users, kirim_notifikasi
from .middleware import ADMIN_SESSION_COOKIE_NAME
from .models import (
    ArsipDokumenDosen,
    Berita,
    DokumenJAD,
    DokumenSKP,
    Dosen,
    KegiatanDosen,
    Notifikasi,
    PejabatPenilaiSKP,
    PengajuanJAD,
    PeriodeSKP,
)


def _require_dosen_ready(request):
    """
    Memastikan pengguna terautentikasi memiliki data dosen tetap aktif.
    Ganti password default bersifat imbauan (pemberitahuan), tidak memblokir akses portal.
    """
    dosen = getattr(request.user, 'data_dosen', None)
    if dosen is None or not dosen.aktif or not dosen.is_dosen_tetap:
        logout(request)
        messages.error(request, 'Akses portal hanya tersedia untuk akun Dosen Tetap yang aktif.')
        return None, redirect('login')

    return dosen, None


def _periode_milik_dosen(request, periode_id):
    """Mengambil periode SKP milik dosen yang berstatus tampil di portal user."""
    dosen, redirect_response = _require_dosen_ready(request)
    if redirect_response:
        return None, None, redirect_response
    periode = get_object_or_404(
        PeriodeSKP.objects.only(
            'id',
            'dosen_id',
            'nama_periode',
            'tahun',
            'tanggal_mulai',
            'tanggal_selesai',
            'status',
        ),
        pk=periode_id,
        dosen=dosen,
        status__in=PeriodeSKP.STATUS_TERLIHAT_USER,
    )
    return dosen, periode, None


def _get_dashboard_counts(dosen_id, periode_ids):
    """
    Menghitung total kegiatan SKP, jumlah per 4 kategori, total dokumen SKP,
    total pengajuan & arsip dokumen JAD, serta total arsip dokumen pribadi dalam 1 query SQL tunggal.
    """
    peng_jad_table = connection.ops.quote_name(PengajuanJAD._meta.db_table)
    dok_jad_table = connection.ops.quote_name(DokumenJAD._meta.db_table)
    arsip_table = connection.ops.quote_name(ArsipDokumenDosen._meta.db_table)

    if not periode_ids:
        sql = (
            f"SELECT "
            f"(SELECT COUNT(*) FROM {peng_jad_table} WHERE dosen_id = %s), "
            f"(SELECT COUNT(*) FROM {dok_jad_table} WHERE dosen_id = %s), "
            f"(SELECT COUNT(*) FROM {arsip_table} WHERE dosen_id = %s)"
        )
        with connection.cursor() as cursor:
            cursor.execute(sql, [dosen_id, dosen_id, dosen_id])
            j_peng_jad, j_dok_jad, j_arsip = cursor.fetchone()
        return (
            0,
            {kode: 0 for kode, _ in KegiatanDosen.KATEGORI_CHOICES},
            0,
            int(j_peng_jad or 0),
            int(j_dok_jad or 0),
            int(j_arsip or 0),
        )

    keg_table = connection.ops.quote_name(KegiatanDosen._meta.db_table)
    dok_table = connection.ops.quote_name(DokumenSKP._meta.db_table)
    placeholders = ', '.join(['%s'] * len(periode_ids))

    sql = (
        f"SELECT "
        f"COUNT(id), "
        f"COALESCE(SUM(CASE WHEN kategori = 'PENGAJARAN' THEN 1 ELSE 0 END), 0), "
        f"COALESCE(SUM(CASE WHEN kategori = 'PENELITIAN' THEN 1 ELSE 0 END), 0), "
        f"COALESCE(SUM(CASE WHEN kategori = 'PENGABDIAN' THEN 1 ELSE 0 END), 0), "
        f"COALESCE(SUM(CASE WHEN kategori = 'PENUNJANG' THEN 1 ELSE 0 END), 0), "
        f"(SELECT COUNT(*) FROM {dok_table} WHERE dosen_id = %s AND periode_id IN ({placeholders})), "
        f"(SELECT COUNT(*) FROM {peng_jad_table} WHERE dosen_id = %s), "
        f"(SELECT COUNT(*) FROM {dok_jad_table} WHERE dosen_id = %s), "
        f"(SELECT COUNT(*) FROM {arsip_table} WHERE dosen_id = %s) "
        f"FROM {keg_table} "
        f"WHERE dosen_id = %s AND periode_id IN ({placeholders})"
    )
    params = [dosen_id, *periode_ids, dosen_id, dosen_id, dosen_id, dosen_id, *periode_ids]
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        total, j_ajar, j_teliti, j_abdi, j_tunjang, j_dok, j_peng_jad, j_dok_jad, j_arsip = cursor.fetchone()

    per_kategori = {
        'PENGAJARAN': int(j_ajar or 0),
        'PENELITIAN': int(j_teliti or 0),
        'PENGABDIAN': int(j_abdi or 0),
        'PENUNJANG': int(j_tunjang or 0),
    }
    return (
        int(total or 0),
        per_kategori,
        int(j_dok or 0),
        int(j_peng_jad or 0),
        int(j_dok_jad or 0),
        int(j_arsip or 0),
    )


def _login_admin_session(request, user, response):
    """Menyimpan sesi login admin pada cookie khusus admin tanpa menimpa sesi dosen."""
    engine = import_module(settings.SESSION_ENGINE)
    admin_session = engine.SessionStore(request.COOKIES.get(ADMIN_SESSION_COOKIE_NAME))
    if not admin_session.is_empty():
        admin_session.flush()
    else:
        admin_session.create()

    backend = getattr(user, 'backend', settings.AUTHENTICATION_BACKENDS[0])
    admin_session[SESSION_KEY] = str(user.pk)
    admin_session[BACKEND_SESSION_KEY] = backend
    admin_session[HASH_SESSION_KEY] = user.get_session_auth_hash()
    admin_session.save()

    response.set_cookie(
        ADMIN_SESSION_COOKIE_NAME,
        admin_session.session_key,
        max_age=settings.SESSION_COOKIE_AGE,
        domain=settings.SESSION_COOKIE_DOMAIN,
        path=settings.SESSION_COOKIE_PATH,
        secure=settings.SESSION_COOKIE_SECURE or None,
        httponly=settings.SESSION_COOKIE_HTTPONLY or None,
        samesite=settings.SESSION_COOKIE_SAMESITE,
    )
    return response


def _start_impersonate_session(request, admin_user, dosen, response):
    """
    Membuat sesi portal dosen (cookie SESSION_COOKIE_NAME) atas nama akun dosen target
    tanpa menyentuh cookie sesi admin (ADMIN_SESSION_COOKIE_NAME).
    """
    engine = import_module(settings.SESSION_ENGINE)
    user_session = engine.SessionStore(request.COOKIES.get(settings.SESSION_COOKIE_NAME))
    if not user_session.is_empty():
        user_session.flush()
    else:
        user_session.create()

    target_user = dosen.user
    backend = settings.AUTHENTICATION_BACKENDS[0]
    jabatan = dosen.jabatan_normalisasi
    if dosen.is_tim_penilai_aa:
        role_label = f'Tim Penilai AA · Dosen Tetap ({jabatan})'
    else:
        role_label = f'Dosen Tetap ({jabatan})'

    user_session[SESSION_KEY] = str(target_user.pk)
    user_session[BACKEND_SESSION_KEY] = backend
    user_session[HASH_SESSION_KEY] = target_user.get_session_auth_hash()
    user_session[IMPERSONATE_SESSION_KEY] = {
        'admin_id': admin_user.pk,
        'admin_name': admin_user.get_full_name() or admin_user.username,
        'dosen_id': dosen.pk,
        'dosen_name': dosen.nama_lengkap,
        'dosen_identitas': dosen.nidn or dosen.nuptk or dosen.nip or target_user.username,
        'role_label': role_label,
    }
    user_session.save()

    response.set_cookie(
        settings.SESSION_COOKIE_NAME,
        user_session.session_key,
        max_age=settings.SESSION_COOKIE_AGE,
        domain=settings.SESSION_COOKIE_DOMAIN,
        path=settings.SESSION_COOKIE_PATH,
        secure=settings.SESSION_COOKIE_SECURE or None,
        httponly=settings.SESSION_COOKIE_HTTPONLY or None,
        samesite=settings.SESSION_COOKIE_SAMESITE,
    )
    return response


@require_POST
def admin_login_as_dosen(request, dosen_id):
    """Khusus Admin: masuk ke portal sebagai akun Dosen Tetap aktif (Mode Login As)."""
    if not (request.user.is_authenticated and (request.user.is_staff or request.user.is_superuser)):
        messages.error(request, 'Fitur Login As hanya dapat digunakan oleh Administrator.')
        return redirect('login')

    dosen = get_object_or_404(Dosen.objects.select_related('user'), pk=dosen_id)
    if not dosen.aktif or not dosen.is_dosen_tetap or not dosen.user_id or not dosen.user.is_active:
        messages.error(
            request,
            f'Tidak dapat Login As sebagai {dosen.nama_lengkap}. Pastikan status Dosen Tetap aktif dan memiliki akun login aktif.',
        )
        return redirect('admin:skp_dosen_changelist')

    response = redirect('dashboard')
    return _start_impersonate_session(request, request.user, dosen, response)


@require_POST
def leave_impersonate(request):
    """Keluar dari mode Login As dan kembali langsung ke Dashboard Admin."""
    is_imp = bool(request.session.get(IMPERSONATE_SESSION_KEY))
    logout(request)
    if is_imp:
        return redirect('admin:index')
    return redirect('login')


def login_dosen(request):
    next_url = request.POST.get('next') or request.GET.get('next') or ''
    just_logged_out = request.GET.get('logged_out') == '1'
    if request.method == 'GET' and request.user.is_authenticated and not just_logged_out:
        dosen = getattr(request.user, 'data_dosen', None)
        if dosen and dosen.aktif and dosen.is_dosen_tetap:
            return redirect('dashboard')

    form = LoginDosenForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        identifier = form.cleaned_data['identifier']
        password = form.cleaned_data['password']

        matches = list(
            Dosen.objects.select_related('user')
            .filter(
                (Q(nidn=identifier) & ~Q(nidn=''))
                | (Q(nuptk=identifier) & ~Q(nuptk=''))
                | (Q(nip=identifier) & ~Q(nip=''))
            )
            [:2]
        )

        if len(matches) > 1:
            messages.error(
                request,
                'Identitas yang dimasukkan terdaftar pada lebih dari satu akun dosen. '
                'Silakan hubungi administrator untuk perbaikan data.',
            )
            return render(request, 'skp/login.html', {'form': form, 'next': next_url})

        if len(matches) == 0:
            admin_user = authenticate(request, username=identifier, password=password)
            if admin_user is not None and admin_user.is_active and (admin_user.is_staff or admin_user.is_superuser):
                if (
                    next_url
                    and next_url.startswith('/admin')
                    and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()})
                ):
                    response = redirect(next_url)
                else:
                    response = redirect('admin:index')
                return _login_admin_session(request, admin_user, response)

            messages.error(
                request,
                'NIDN / NUPTK / NIP / Username atau password yang Anda masukkan salah.',
            )
            return render(request, 'skp/login.html', {'form': form, 'next': next_url})

        dosen = matches[0]
        if not dosen.is_dosen_tetap:
            messages.error(
                request,
                'Akses portal Sistem JAD hanya berlaku untuk Dosen Tetap aktif. '
                'Data Dosen Tidak Tetap dikelola Admin untuk keperluan Arsip Dokumen.',
            )
            return render(request, 'skp/login.html', {'form': form, 'next': next_url})

        if not dosen.aktif or dosen.user is None or not dosen.user.is_active:
            messages.error(
                request,
                'Akun dosen tidak ditemukan atau sedang tidak aktif.',
            )
            return render(request, 'skp/login.html', {'form': form, 'next': next_url})

        user = dosen.user
        if not user.check_password(password):
            messages.error(
                request,
                'NIDN / NUPTK / NIP / Username atau password yang Anda masukkan salah.',
            )
            return render(request, 'skp/login.html', {'form': form, 'next': next_url})

        user.backend = settings.AUTHENTICATION_BACKENDS[0]
        login(request, user)
        request.session.pop('pw_notice_dismissed', None)
        request.session.set_expiry(60 * 60 * 24 * 30)

        if (
            next_url
            and not next_url.startswith('/admin')
            and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()})
        ):
            return redirect(next_url)
        return redirect('dashboard')

    return render(request, 'skp/login.html', {'form': form, 'next': next_url})


@login_required(login_url='login')
def ganti_password(request):
    dosen = getattr(request.user, 'data_dosen', None)
    if dosen is None or not dosen.aktif or not dosen.is_dosen_tetap:
        logout(request)
        messages.error(request, 'Data dosen tidak ditemukan atau tidak aktif.')
        return redirect('login')

    if request.session.get(IMPERSONATE_SESSION_KEY):
        messages.info(
            request,
            'Anda sedang dalam mode Login As. Gunakan aksi Reset Password di panel Admin jika ingin mengubah sandi dosen.',
        )
        return redirect('dashboard')

    form = GantiPasswordForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        password_baru = form.cleaned_data['password_baru']
        request.user.set_password(password_baru)
        request.user.save(update_fields=['password'])

        dosen.wajib_ganti_password = False
        dosen.save(update_fields=['wajib_ganti_password'])

        update_session_auth_hash(request, request.user)
        request.session.set_expiry(60 * 60 * 24 * 30)
        request.session.save()
        messages.success(request, 'Password berhasil diperbarui.')
        return redirect('dashboard')

    return render(request, 'skp/ganti_password.html', {'form': form, 'dosen': dosen})


@login_required(login_url='login')
def dashboard(request):
    dosen, redirect_response = _require_dosen_ready(request)
    if redirect_response:
        return redirect_response

    periode_list = list(
        PeriodeSKP.objects.filter(
            dosen=dosen,
            status__in=PeriodeSKP.STATUS_TERLIHAT_USER,
        )
        .only('id', 'nama_periode', 'tahun', 'tanggal_mulai', 'tanggal_selesai', 'status')
        .order_by('-tahun', 'tanggal_mulai')
    )
    periode_ids = [periode.id for periode in periode_list]
    (
        jumlah_kegiatan,
        per_kategori,
        jumlah_dokumen,
        jumlah_pengajuan_jad,
        jumlah_dokumen_jad,
        jumlah_arsip_pribadi,
    ) = _get_dashboard_counts(dosen.id, periode_ids)

    berita_list = list(
        Berita.objects.filter(aktif=True)
        .only('id', 'judul', 'isi', 'tautan', 'disematkan', 'dibuat_pada')
        .order_by('-disematkan', '-dibuat_pada', '-id')[:10]
    )

    ringkasan = [
        {
            'kode': kode,
            'nama': nama,
            'jumlah': per_kategori[kode],
        }
        for kode, nama in KegiatanDosen.KATEGORI_CHOICES
    ]

    info_jad = dosen.info_kenaikan_jad

    context = {
        'dosen': dosen,
        'info_jad': info_jad,
        'allowed_jad_ranks': dosen.jenjang_tujuan_tersedia,
        'jumlah_pengajuan_jad': jumlah_pengajuan_jad,
        'jumlah_dokumen_jad': jumlah_dokumen_jad,
        'jumlah_arsip_pribadi': jumlah_arsip_pribadi,
        'jumlah_total_arsip': jumlah_arsip_pribadi,
        'berita_list': berita_list,
        'is_penilai_aa': bool(dosen.is_tim_penilai_aa or request.user.is_staff or request.user.is_superuser),
        'periode_list': periode_list,
        'ringkasan': ringkasan,
        'jumlah_kegiatan': jumlah_kegiatan,
        'jumlah_dokumen': jumlah_dokumen,
        'periode_utama': next(
            (periode for periode in periode_list if periode.status == 'DIBUKA'),
            periode_list[0] if periode_list else None,
        ),
    }
    return render(request, 'skp/dashboard.html', context)


@login_required(login_url='login')
def profil_dosen(request):
    dosen, redirect_response = _require_dosen_ready(request)
    if redirect_response:
        return redirect_response

    if request.method == 'POST' and request.POST.get('hapus_foto') == '1':
        if dosen.has_foto_profil:
            old_name = dosen.foto_profil.name if dosen.foto_profil else ''
            storage = dosen.foto_profil.storage if dosen.foto_profil else None
            dosen.foto_profil = None
            dosen.foto_profil_data = None
            dosen.foto_profil_mime = ''
            dosen.foto_profil_nama = ''
            dosen.save(update_fields=['foto_profil', 'foto_profil_data', 'foto_profil_mime', 'foto_profil_nama'])
            if old_name and storage:
                try:
                    storage.delete(old_name)
                except Exception:
                    pass
            messages.success(request, 'Foto profil berhasil dihapus.')
        return redirect('profil_dosen')

    old_tmt = dosen.tmt
    form = ProfilDosenForm(request.POST or None, request.FILES or None, instance=dosen)
    if request.method == 'POST' and form.is_valid():
        dosen = form.save()
        if dosen.tmt and dosen.tmt != old_tmt:
            dosen.buat_periode_skp_otomatis()
        messages.success(request, 'Profil dosen berhasil diperbarui.')
        return redirect('profil_dosen')

    return render(request, 'skp/profil.html', {'form': form, 'dosen': dosen})


@login_required(login_url='login')
def foto_profil_dosen(request, dosen_id):
    dosen_aktif = getattr(request.user, 'data_dosen', None)
    boleh_lihat = (
        request.user.is_staff
        or request.user.is_superuser
        or (dosen_aktif is not None and (dosen_aktif.id == dosen_id or dosen_aktif.is_tim_penilai_aa))
    )
    if not boleh_lihat:
        raise Http404('Foto profil tidak ditemukan.')

    target = get_object_or_404(
        Dosen.objects.only('id', 'foto_profil', 'foto_profil_data', 'foto_profil_mime', 'foto_profil_nama'),
        pk=dosen_id,
    )
    if target.foto_profil_data:
        response = HttpResponse(
            bytes(target.foto_profil_data),
            content_type=target.foto_profil_mime or 'image/jpeg',
        )
        response['Cache-Control'] = 'private, max-age=300'
        return response

    if not target.foto_profil:
        raise Http404('Foto profil tidak tersedia.')

    try:
        file_handle = target.foto_profil.open('rb')
    except (FileNotFoundError, OSError):
        raise Http404('File foto profil tidak ditemukan di penyimpanan.')

    fname = (target.foto_profil.name or '').lower()
    if fname.endswith('.png'):
        ctype = 'image/png'
    elif fname.endswith('.webp'):
        ctype = 'image/webp'
    else:
        ctype = 'image/jpeg'

    response = FileResponse(file_handle, content_type=ctype)
    response['Cache-Control'] = 'private, max-age=300'
    return response


@login_required(login_url='login')
def pembuatan_dokumen(request):
    """
    Halaman Pembuatan Dokumen yang menyatukan 2 kelompok terpisah (berlaku untuk semua dosen):
    1. Pembuatan 6 Berkas Draft JAD (mengikuti jenjang aktif sesuai JAD terakhir dosen)
    2. Pembuatan SKP (periode SKP yang dibuka Admin -> input kegiatan -> rekap -> Word SKP)
    Terpisah dari halaman Pengajuan JAD (/jad/).
    """
    dosen, redirect_response = _require_dosen_ready(request)
    if redirect_response:
        return redirect_response

    tab = 'skp' if request.GET.get('tab') == 'skp' else 'jad'

    pengajuan_list = list(
        PengajuanJAD.objects.filter(dosen=dosen)
        .prefetch_related('karya_ilmiah', 'dokumen_jad')
        .order_by('-updated_at', '-id')
    )
    periode_list = list(
        PeriodeSKP.objects.filter(
            dosen=dosen,
            status__in=PeriodeSKP.STATUS_TERLIHAT_USER,
        )
        .only('id', 'nama_periode', 'tahun', 'tanggal_mulai', 'tanggal_selesai', 'status')
        .order_by('-tahun', 'tanggal_mulai')
    )
    info_jad = dosen.info_kenaikan_jad
    allowed_ranks = set(dosen.jenjang_tujuan_tersedia)
    jabatan_sekarang = info_jad['jabatan_saat_ini']

    jenjang_cards = [
        {
            'nama': 'Asisten Ahli',
            'badge': 'Internal PTS · 6 Berkas',
            'badge_class': 'bg-warning text-dark',
            'desc': 'Siapkan 6 draft berkas usulan Asisten Ahli (BA Komite, Pakta, BA Senat, Surat Pengantar & Pernyataan).',
            'query': 'jalur=ASISTEN_AHLI&tujuan=Asisten+Ahli',
            'btn_label': '+ Buat Draft 6 Berkas AA',
            'btn_class': 'btn-primary',
            'aktif': 'Asisten Ahli' in allowed_ranks,
            'is_current': jabatan_sekarang == 'Asisten Ahli',
        },
        {
            'nama': 'Lektor',
            'badge': 'JAD PDDIKTI · 6 Berkas',
            'badge_class': 'badge-tambahan',
            'desc': 'Siapkan 6 draft berkas Word pengusulan kenaikan ke Lektor.',
            'query': 'jalur=LEKTOR_KE_ATAS&tujuan=Lektor',
            'btn_label': '+ Buat Draft 6 Berkas Lektor',
            'btn_class': 'btn-outline-primary',
            'aktif': 'Lektor' in allowed_ranks,
            'is_current': jabatan_sekarang == 'Lektor',
        },
        {
            'nama': 'Lektor Kepala',
            'badge': 'JAD PDDIKTI · 6 Berkas',
            'badge_class': 'badge-tambahan',
            'desc': 'Siapkan 6 draft berkas Word pengusulan kenaikan ke Lektor Kepala.',
            'query': 'jalur=LEKTOR_KE_ATAS&tujuan=Lektor+Kepala',
            'btn_label': '+ Buat Draft Lektor Kepala',
            'btn_class': 'btn-outline-primary',
            'aktif': 'Lektor Kepala' in allowed_ranks,
            'is_current': jabatan_sekarang == 'Lektor Kepala',
        },
        {
            'nama': 'Profesor/Guru Besar',
            'badge': 'JAD PDDIKTI · 6 Berkas',
            'badge_class': 'badge-tambahan',
            'desc': 'Siapkan 6 draft berkas Word pengusulan kenaikan ke Profesor/Guru Besar.',
            'query': 'jalur=LEKTOR_KE_ATAS&tujuan=Profesor%2FGuru+Besar',
            'btn_label': '+ Buat Draft Profesor/GB',
            'btn_class': 'btn-outline-primary',
            'aktif': 'Profesor/Guru Besar' in allowed_ranks,
            'is_current': jabatan_sekarang == 'Profesor/Guru Besar',
        },
    ]

    return render(
        request,
        'skp/pembuatan_dokumen.html',
        {
            'dosen': dosen,
            'tab': tab,
            'info_jad': info_jad,
            'jenjang_cards': jenjang_cards,
            'pengajuan_list': pengajuan_list,
            'periode_list': periode_list,
        },
    )


@login_required(login_url='login')
def periode_skp(request):
    dosen, redirect_response = _require_dosen_ready(request)
    if redirect_response:
        return redirect_response

    periode_list = (
        PeriodeSKP.objects.filter(
            dosen=dosen,
            status__in=PeriodeSKP.STATUS_TERLIHAT_USER,
        )
        .only('id', 'nama_periode', 'tahun', 'tanggal_mulai', 'tanggal_selesai', 'status')
        .order_by('-tahun', 'tanggal_mulai')
    )
    return render(
        request,
        'skp/periode.html',
        {
            'dosen': dosen,
            'periode_list': periode_list,
        },
    )


@login_required(login_url='login')
def daftar_kegiatan(request, periode_id, kategori):
    dosen, periode, redirect_response = _periode_milik_dosen(request, periode_id)
    if redirect_response:
        return redirect_response

    kategori_upper = kategori.upper()
    kategori_valid = dict(KegiatanDosen.KATEGORI_CHOICES)
    if kategori_upper not in kategori_valid:
        raise Http404('Kategori kegiatan tidak tersedia.')

    periode_dibuka = periode.status == 'DIBUKA'
    items = (
        KegiatanDosen.objects.filter(
            dosen=dosen,
            periode=periode,
            kategori=kategori_upper,
        )
        .only(
            'id',
            'kategori',
            'judul_kegiatan',
            'uraian_kegiatan',
            'periode_genap',
            'uraian_genap',
            'periode_ganjil',
            'uraian_ganjil',
            'judul_jurnal',
            'indeks_jurnal',
            'tautan_bukti',
            'kategori_pelaksanaan',
            'tahun_kegiatan',
            'nomor_sk',
            'profesi_peran',
            'bukti_dukung',
            'tanggal_kegiatan',
        )
        .order_by('-tanggal_kegiatan', 'judul_kegiatan')
    )

    form = KegiatanDosenForm(
        request.POST or None,
        request.FILES or None,
        kategori_awal=kategori_upper,
        periode=periode,
    )

    if request.method == 'POST':
        if not periode_dibuka:
            messages.error(request, 'Periode SKP sudah ditutup. Kegiatan tidak dapat ditambahkan.')
            return redirect(
                'daftar_kegiatan',
                periode_id=periode.id,
                kategori=kategori_upper.lower(),
            )
        if form.is_valid():
            item = form.save(commit=False)
            item.dosen = dosen
            item.periode = periode
            item.kategori = kategori_upper
            try:
                item.full_clean()
                item.save()
                messages.success(request, 'Kegiatan berhasil ditambahkan.')
                return redirect(
                    'daftar_kegiatan',
                    periode_id=periode.id,
                    kategori=kategori_upper.lower(),
                )
            except ValidationError as exc:
                for err in exc.messages:
                    messages.error(request, err)

    return render(
        request,
        'skp/kegiatan.html',
        {
            'dosen': dosen,
            'periode': periode,
            'periode_dibuka': periode_dibuka,
            'kategori': kategori_upper,
            'kategori_nama': kategori_valid[kategori_upper],
            'kategori_tree': KegiatanDosen.get_kategori_pelaksanaan_tree(kategori_upper),
            'items': items,
            'form': form,
        },
    )


@login_required(login_url='login')
def edit_kegiatan(request, kegiatan_id):
    dosen, redirect_response = _require_dosen_ready(request)
    if redirect_response:
        return redirect_response

    item = get_object_or_404(
        KegiatanDosen.objects.select_related('periode'),
        pk=kegiatan_id,
        dosen=dosen,
        periode__status__in=PeriodeSKP.STATUS_TERLIHAT_USER,
    )
    if item.periode.status != 'DIBUKA':
        messages.error(request, 'Periode SKP sudah ditutup. Kegiatan tidak dapat diubah.')
        return redirect(
            'daftar_kegiatan',
            periode_id=item.periode_id,
            kategori=item.kategori.lower(),
        )

    form = KegiatanDosenForm(
        request.POST or None,
        request.FILES or None,
        instance=item,
        kategori_awal=item.kategori,
        periode=item.periode,
    )

    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        updated.dosen = dosen
        updated.periode = item.periode
        updated.kategori = item.kategori
        try:
            updated.full_clean()
            updated.save()
            messages.success(request, 'Kegiatan berhasil diperbarui.')
            return redirect(
                'daftar_kegiatan',
                periode_id=updated.periode_id,
                kategori=updated.kategori.lower(),
            )
        except ValidationError as exc:
            for err in exc.messages:
                messages.error(request, err)

    return render(
        request,
        'skp/edit_kegiatan.html',
        {
            'dosen': dosen,
            'form': form,
            'item': item,
            'kategori_tree': KegiatanDosen.get_kategori_pelaksanaan_tree(item.kategori),
        },
    )


@login_required(login_url='login')
@require_POST
def hapus_kegiatan(request, kegiatan_id):
    dosen, redirect_response = _require_dosen_ready(request)
    if redirect_response:
        return redirect_response

    item = get_object_or_404(
        KegiatanDosen.objects.select_related('periode'),
        pk=kegiatan_id,
        dosen=dosen,
        periode__status__in=PeriodeSKP.STATUS_TERLIHAT_USER,
    )
    periode_id = item.periode_id
    kategori = item.kategori.lower()
    if item.periode.status != 'DIBUKA':
        messages.error(request, 'Periode SKP sudah ditutup. Kegiatan tidak dapat dihapus.')
        return redirect('daftar_kegiatan', periode_id=periode_id, kategori=kategori)

    if item.file_bukti_dukung:
        item.file_bukti_dukung.delete(save=False)
    item.delete()
    messages.success(request, 'Kegiatan berhasil dihapus.')
    return redirect('daftar_kegiatan', periode_id=periode_id, kategori=kategori)


@login_required(login_url='login')
def rekap_skp(request, periode_id):
    dosen, periode, redirect_response = _periode_milik_dosen(request, periode_id)
    if redirect_response:
        return redirect_response

    items = list(
        KegiatanDosen.objects.filter(dosen=dosen, periode=periode)
        .only(
            'id',
            'kategori',
            'kelompok_hasil',
            'judul_kegiatan',
            'uraian_kegiatan',
            'periode_genap',
            'uraian_genap',
            'periode_ganjil',
            'uraian_ganjil',
            'judul_jurnal',
            'indeks_jurnal',
            'tautan_bukti',
            'kategori_pelaksanaan',
            'tahun_kegiatan',
            'nomor_sk',
            'profesi_peran',
            'indikator_target',
            'bukti_dukung',
        )
        .order_by('kategori', 'kelompok_hasil', 'judul_kegiatan')
    )

    ringkasan = [
        {
            'kode': kode,
            'nama': nama,
            'jumlah': sum(1 for x in items if x.kategori == kode),
        }
        for kode, nama in KegiatanDosen.KATEGORI_CHOICES
    ]

    hasil_utama = [x for x in items if x.kelompok_hasil == 'UTAMA']
    hasil_tambahan = [x for x in items if x.kelompok_hasil == 'TAMBAHAN']
    pejabat_aktif = (
        PejabatPenilaiSKP.objects.filter(aktif=True)
        .only('id', 'nama_lengkap', 'jabatan')
        .first()
    )

    return render(
        request,
        'skp/rekap.html',
        {
            'dosen': dosen,
            'periode': periode,
            'items': items,
            'hasil_utama': hasil_utama,
            'hasil_tambahan': hasil_tambahan,
            'total_kegiatan': len(items),
            'ringkasan': ringkasan,
            'pejabat_aktif': pejabat_aktif,
        },
    )


@login_required(login_url='login')
def generate_skp(request, periode_id):
    dosen, periode, redirect_response = _periode_milik_dosen(request, periode_id)
    if redirect_response:
        return redirect_response

    pejabat_aktif = PejabatPenilaiSKP.get_aktif()
    if pejabat_aktif is None:
        messages.error(
            request,
            'Pejabat penilai SKP yang aktif belum diatur oleh administrator. '
            'Dokumen SKP belum dapat dibuat.',
        )
        return redirect('rekap_skp', periode_id=periode.id)

    kegiatan_list = list(
        KegiatanDosen.objects.filter(dosen=dosen, periode=periode).order_by('id')
    )

    try:
        output = generate_skp_docx(dosen, periode, kegiatan_list, pejabat_aktif)
    except Exception as exc:
        messages.error(request, f'Dokumen SKP gagal dibuat: {exc}')
        return redirect('rekap_skp', periode_id=periode.id)

    safe_name = (
        ''.join(c for c in dosen.nama_lengkap if c.isalnum() or c in (' ', '-', '_'))
        .strip()
        .replace(' ', '_')
    ) or 'Dosen'
    filename = f'SKP_{safe_name}_{periode.tahun}.docx'

    # Simpan metadata riwayat saja (0 byte storage — Word dibuat langsung on-the-fly di memori)
    dokumen = DokumenSKP.objects.create(dosen=dosen, periode=periode, nama_file=filename)

    # Notifikasi pembuatan dokumen SKP khusus hanya ke Admin (tidak ke akun Validator/Asesor)
    kirim_notifikasi(
        get_admin_users(),
        kategori='SKP_PERIODE',
        judul=f'Dokumen SKP Dibuat: {dosen.nama_lengkap}',
        pesan=f'Dosen {dosen.nama_lengkap} telah membuat dokumen {periode.nama_periode} ({filename}).',
        tautan=f'/admin/skp/dokumenskp/{dokumen.id}/change/',
    )

    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required(login_url='login')
def riwayat_dokumen(request):
    dosen, redirect_response = _require_dosen_ready(request)
    if redirect_response:
        return redirect_response

    upload_form = ArsipDokumenDosenForm(request.POST or None)
    if request.method == 'POST':
        if upload_form.is_valid():
            arsip_obj = upload_form.save(commit=False)
            arsip_obj.dosen = dosen
            arsip_obj.diunggah_oleh = request.user
            arsip_obj.save()
            messages.success(
                request,
                f'Dokumen "{arsip_obj.judul}" ({arsip_obj.get_kategori_display()}) berhasil disimpan ke Arsip Dokumen.',
            )
            return redirect('riwayat_dokumen')

    arsip_pribadi_list = list(
        ArsipDokumenDosen.objects.filter(dosen=dosen)
        .only('id', 'kategori', 'judul', 'nomor_dokumen', 'tahun', 'nama_file', 'link_drive', 'file_dokumen', 'diunggah_pada')
        .order_by('-diunggah_pada', '-id')
    )
    kat_counts = {
        'SEMUA': len(arsip_pribadi_list),
        'SK_JAFUNG': sum(1 for x in arsip_pribadi_list if x.kategori == 'SK_JAFUNG'),
        'IJAZAH': sum(1 for x in arsip_pribadi_list if x.kategori == 'IJAZAH'),
        'SERDOS': sum(1 for x in arsip_pribadi_list if x.kategori == 'SERDOS'),
        'LAINNYA': sum(1 for x in arsip_pribadi_list if x.kategori == 'LAINNYA'),
    }

    return render(
        request,
        'skp/riwayat.html',
        {
            'dosen': dosen,
            'upload_form': upload_form,
            'arsip_pribadi_list': arsip_pribadi_list,
            'kat_counts': kat_counts,
        },
    )


def unduh_arsip_dokumen(request, arsip_id):
    """Unduh dokumen Arsip Dokumen Dosen (SK Jafung, Ijazah, Serdos) untuk Dosen pemilik & Admin."""
    is_admin_ctx = request.path.startswith('/admin/')
    if not request.user.is_authenticated:
        return redirect('admin:login' if is_admin_ctx else 'login')

    arsip = get_object_or_404(
        ArsipDokumenDosen.objects.select_related('dosen'),
        pk=arsip_id,
    )
    is_admin = bool(request.user.is_staff or request.user.is_superuser)
    dosen_aktif = getattr(request.user, 'data_dosen', None)
    if not is_admin and (dosen_aktif is None or arsip.dosen_id != dosen_aktif.id):
        raise Http404('Arsip dokumen tidak ditemukan.')

    if arsip.link_drive:
        return redirect(arsip.link_drive)

    if not arsip.file_dokumen:
        raise Http404('Tautan atau file arsip dokumen tidak ditemukan.')

    try:
        file_obj = arsip.file_dokumen.open('rb')
    except (FileNotFoundError, OSError) as exc:
        raise Http404('File arsip dokumen tidak ditemukan di penyimpanan.') from exc

    download_name = arsip.nama_file or Path(arsip.file_dokumen.name).name
    import mimetypes
    ctype, _ = mimetypes.guess_type(download_name)
    return FileResponse(
        file_obj,
        as_attachment=True,
        filename=download_name,
        content_type=ctype or 'application/octet-stream',
    )


@require_POST
@login_required(login_url='login')
def hapus_arsip_dokumen(request, arsip_id):
    dosen, redirect_response = _require_dosen_ready(request)
    if redirect_response:
        return redirect_response

    arsip = get_object_or_404(ArsipDokumenDosen, pk=arsip_id, dosen=dosen)
    judul = arsip.judul
    if arsip.file_dokumen:
        old_name = arsip.file_dokumen.name
        storage = arsip.file_dokumen.storage
        try:
            storage.delete(old_name)
        except Exception:
            pass
    arsip.delete()
    messages.success(request, f'Dokumen "{judul}" berhasil dihapus dari Arsip Dokumen.')
    return redirect('riwayat_dokumen')


@login_required(login_url='login')
def unduh_dokumen(request, dokumen_id):
    dosen, redirect_response = _require_dosen_ready(request)
    if redirect_response:
        return redirect_response

    dokumen = get_object_or_404(
        DokumenSKP.objects.select_related('periode'),
        pk=dokumen_id,
        dosen=dosen,
        periode__status__in=PeriodeSKP.STATUS_TERLIHAT_USER,
    )

    if dokumen.file_dokumen:
        try:
            file_obj = dokumen.file_dokumen.open('rb')
            return FileResponse(
                file_obj,
                as_attachment=True,
                filename=dokumen.nama_file,
            )
        except (FileNotFoundError, OSError):
            pass

    pejabat_aktif = PejabatPenilaiSKP.get_aktif()
    if pejabat_aktif is None:
        raise Http404('Pejabat penilai SKP belum diatur sehingga dokumen belum dapat dibuat ulang.')
    kegiatan_list = list(
        KegiatanDosen.objects.filter(dosen=dosen, periode=dokumen.periode).order_by('id')
    )
    output = generate_skp_docx(dosen, dokumen.periode, kegiatan_list, pejabat_aktif)
    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )
    response['Content-Disposition'] = f'attachment; filename="{dokumen.nama_file}"'
    return response


@lru_cache(maxsize=4)
def _load_static_img_bytes(filename):
    asset_path = (
        Path(__file__).resolve().parent
        / 'static'
        / 'skp'
        / 'img'
        / filename
    )
    return asset_path.read_bytes()


def _serve_cached_asset(filename, content_type):
    try:
        data = _load_static_img_bytes(filename)
    except OSError as exc:
        raise Http404('Aset gambar tidak ditemukan.') from exc
    response = HttpResponse(data, content_type=content_type)
    response['Cache-Control'] = 'public, max-age=31536000, immutable'
    return response


def bg_kampus_image(request):
    """Menyajikan gambar latar kampus dengan cache jangka panjang untuk lokal & Vercel."""
    return _serve_cached_asset('kampus_nusa_putra.jpg', 'image/jpeg')


def logo_icon_png(request):
    """Menyajikan ikon logo Universitas Nusa Putra (PNG) untuk favicon tab browser."""
    return _serve_cached_asset('logo_nusa_putra_icon.png', 'image/png')


def favicon_ico(request):
    """Menyajikan favicon.ico Universitas Nusa Putra untuk seluruh halaman website."""
    return _serve_cached_asset('favicon.ico', 'image/x-icon')


@require_POST
def logout_dosen(request):
    is_imp = bool(request.session.get(IMPERSONATE_SESSION_KEY))
    logout(request)
    if is_imp:
        return redirect('admin:index')
    return redirect('login')


def _safe_notif_redirect(target_url, fallback_name):
    url = (target_url or '').strip()
    if url.startswith('/') and not url.startswith('//'):
        return redirect(url)
    return redirect(fallback_name)


def baca_notifikasi(request, notif_id):
    is_admin_ctx = request.path.startswith('/admin/')
    if not request.user.is_authenticated:
        return redirect('admin:login' if is_admin_ctx else 'login')

    notif = get_object_or_404(Notifikasi, pk=notif_id, penerima=request.user)
    if not notif.sudah_dibaca:
        notif.sudah_dibaca = True
        notif.save(update_fields=['sudah_dibaca'])

    fallback = 'admin:index' if is_admin_ctx else 'dashboard'
    return _safe_notif_redirect(notif.tautan, fallback)


@require_POST
def baca_semua_notifikasi(request):
    is_admin_ctx = request.path.startswith('/admin/')
    if not request.user.is_authenticated:
        return redirect('admin:login' if is_admin_ctx else 'login')

    Notifikasi.objects.filter(penerima=request.user, sudah_dibaca=False).update(sudah_dibaca=True)
    fallback = 'admin:index' if is_admin_ctx else 'dashboard'
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or ''
    if next_url.startswith('http://') or next_url.startswith('https://'):
        from urllib.parse import urlsplit
        parsed = urlsplit(next_url)
        next_url = parsed.path + (f'?{parsed.query}' if parsed.query else '')
    return _safe_notif_redirect(next_url, fallback)


def _extract_next_notif_url(request):
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or ''
    if next_url.startswith('http://') or next_url.startswith('https://'):
        from urllib.parse import urlsplit
        parsed = urlsplit(next_url)
        next_url = parsed.path + (f'?{parsed.query}' if parsed.query else '')
    return next_url


@require_POST
def hapus_notifikasi(request, notif_id):
    """Menghapus satu notifikasi milik akun yang sedang login (berlaku untuk semua akun)."""
    is_admin_ctx = request.path.startswith('/admin/')
    if not request.user.is_authenticated:
        return redirect('admin:login' if is_admin_ctx else 'login')

    Notifikasi.objects.filter(pk=notif_id, penerima=request.user).delete()
    fallback = 'admin:index' if is_admin_ctx else 'dashboard'
    return _safe_notif_redirect(_extract_next_notif_url(request), fallback)


@require_POST
def hapus_semua_notifikasi(request):
    """Menghapus seluruh notifikasi milik akun yang sedang login (berlaku untuk semua akun)."""
    is_admin_ctx = request.path.startswith('/admin/')
    if not request.user.is_authenticated:
        return redirect('admin:login' if is_admin_ctx else 'login')

    Notifikasi.objects.filter(penerima=request.user).delete()
    fallback = 'admin:index' if is_admin_ctx else 'dashboard'
    return _safe_notif_redirect(_extract_next_notif_url(request), fallback)


@require_POST
@login_required(login_url='login')
def tutup_peringatan_password(request):
    """Menyembunyikan banner peringatan password default untuk sesi login saat ini saja."""
    request.session['pw_notice_dismissed'] = True
    request.session.save()
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True})
    return _safe_notif_redirect(_extract_next_notif_url(request), 'dashboard')
