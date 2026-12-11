import json
from datetime import date

from django.contrib import messages
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .jad_docx_generator import (
    AA_DOC_CODES,
    LEKTOR_DOC_CODES,
    _safe_filename,
    generate_jad_bundle_zip,
    generate_jad_document_bytes,
)
from .jad_forms import (
    KaryaIlmiahFormSet,
    KonversiKinerjaFormSet,
    PAKPrestasiFormSet,
    PengajuanJADForm,
    PenilaianAAForm,
    UploadDokumenAAForm,
)
from .models import DokumenJAD, Dosen, PengajuanJAD
from .notifications import get_admin_users, get_penilai_non_admin_users, kirim_notifikasi

DOC_LABELS = dict(DokumenJAD.JENIS_CHOICES)

PIE_COLORS = {
    'Tenaga Pengajar': '#94A3B8',
    'Asisten Ahli': '#D97706',
    'Lektor': '#7E1A4C',
    'Lektor Kepala': '#2563EB',
    'Profesor/Guru Besar': '#059669',
}


def is_user_tim_penilai_aa(user):
    """
    Mengecek apakah user termasuk 4 akun akses penuh Validator/Asesor Asisten Ahli:
    Admin (is_staff/is_superuser) atau Dosen bertanda is_tim_penilai_aa=True
    (Dede Sukmawan, Dr. Samsul Pahmi, Dr. Kurniawan).
    """
    if not user or not user.is_authenticated:
        return False
    if user.is_staff or user.is_superuser:
        return True
    dosen = getattr(user, 'data_dosen', None)
    return bool(dosen and dosen.aktif and dosen.is_dosen_tetap and dosen.is_tim_penilai_aa)


def _actor_context(request):
    """Menentukan konteks pengguna (Admin vs Portal Dosen) beserta hak akses Tim Penilai AA."""
    user = request.user
    is_admin_ctx = request.path.startswith('/admin/jad')
    if not user.is_authenticated:
        return None, False, False, is_admin_ctx, redirect('login')

    dosen = getattr(user, 'data_dosen', None)
    is_penilai = is_user_tim_penilai_aa(user)

    if is_admin_ctx:
        if not (user.is_staff or user.is_superuser):
            return None, False, False, True, redirect('login')
        return dosen, True, True, True, None

    if dosen is None or not dosen.aktif or not dosen.is_dosen_tetap:
        if user.is_staff or user.is_superuser:
            return None, True, True, False, None
        messages.error(request, 'Akses Sistem JAD hanya tersedia untuk akun Dosen Tetap yang aktif.')
        return None, False, False, False, redirect('login')

    return dosen, is_penilai, (user.is_staff or user.is_superuser), False, None


def _base_nav_ctx(is_admin_ctx, is_penilai, dosen):
    return {
        'is_admin_ctx': is_admin_ctx,
        'is_penilai_aa': is_penilai,
        'dosen': dosen,
        'jad_prefix': '/admin/jad' if is_admin_ctx else '/jad',
    }


def _archive_jad_file(pengajuan, code, filename, content_bytes, user):
    """Mencatat metadata riwayat generate Word JAD tanpa menyimpan file fisik (0 byte storage)."""
    return DokumenJAD.objects.create(
        pengajuan=pengajuan,
        dosen=pengajuan.dosen,
        jenis_dokumen=code,
        nama_file=filename,
        dibuat_oleh=user if (user and user.is_authenticated) else None,
    )


# ==========================================
# PORTAL PENGAJUAN JAD (DOSEN & PENILAI)
# ==========================================

def jad_list(request):
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir
    if dosen is None and is_penilai:
        return redirect('admin_jad_panel_aa' if is_admin_ctx else 'jad_panel_aa')

    pengajuan_list = list(
        PengajuanJAD.objects.filter(dosen=dosen)
        .prefetch_related('karya_ilmiah', 'dokumen_jad')
        .order_by('-updated_at', '-id')
    )
    info_jad = dosen.info_kenaikan_jad
    allowed_ranks = set(dosen.jenjang_tujuan_tersedia)
    jabatan_sekarang = info_jad['jabatan_saat_ini']

    jenjang_cards = [
        {
            'nama': 'Asisten Ahli',
            'jalur': 'ASISTEN_AHLI',
            'badge': 'Internal PTS',
            'badge_class': 'bg-warning text-dark',
            'desc': 'Pengajuan & SK Rektor.',
            'btn_label': 'Ajukan →',
            'btn_class': 'btn-outline-primary',
            'query': 'jalur=ASISTEN_AHLI&tujuan=Asisten+Ahli',
            'aktif': 'Asisten Ahli' in allowed_ranks,
            'is_current': jabatan_sekarang == 'Asisten Ahli',
        },
        {
            'nama': 'Lektor',
            'jalur': 'LEKTOR_KE_ATAS',
            'badge': 'JAD PDDIKTI',
            'badge_class': 'badge-tambahan',
            'desc': 'Draft 6 berkas Word.',
            'btn_label': 'Buat Draft →',
            'btn_class': 'btn-primary',
            'query': 'jalur=LEKTOR_KE_ATAS&tujuan=Lektor',
            'aktif': 'Lektor' in allowed_ranks,
            'is_current': jabatan_sekarang == 'Lektor',
        },
        {
            'nama': 'Lektor Kepala',
            'jalur': 'LEKTOR_KE_ATAS',
            'badge': 'JAD PDDIKTI',
            'badge_class': 'badge-tambahan',
            'desc': 'Draft 6 berkas Word.',
            'btn_label': 'Buat Draft →',
            'btn_class': 'btn-primary',
            'query': 'jalur=LEKTOR_KE_ATAS&tujuan=Lektor+Kepala',
            'aktif': 'Lektor Kepala' in allowed_ranks,
            'is_current': jabatan_sekarang == 'Lektor Kepala',
        },
        {
            'nama': 'Profesor/Guru Besar',
            'jalur': 'LEKTOR_KE_ATAS',
            'badge': 'JAD PDDIKTI',
            'badge_class': 'badge-tambahan',
            'desc': 'Draft 6 berkas Word.',
            'btn_label': 'Buat Draft →',
            'btn_class': 'btn-primary',
            'query': 'jalur=LEKTOR_KE_ATAS&tujuan=Profesor%2FGuru+Besar',
            'aktif': 'Profesor/Guru Besar' in allowed_ranks,
            'is_current': jabatan_sekarang == 'Profesor/Guru Besar',
        },
    ]

    ctx = {
        **_base_nav_ctx(is_admin_ctx, is_penilai, dosen),
        'pengajuan_list': pengajuan_list,
        'info_jad': info_jad,
        'jenjang_cards': jenjang_cards,
    }
    return render(request, 'skp/jad/list.html', ctx)


def jad_create_or_edit(request, pengajuan_id=None):
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir

    pengajuan = None
    target_dosen = dosen
    pilih_dosen_mode = False
    dosen_choices = None

    if pengajuan_id is not None:
        pengajuan = get_object_or_404(
            PengajuanJAD.objects.select_related('dosen'),
            pk=pengajuan_id,
        )
        if not is_penilai and (dosen is None or pengajuan.dosen_id != dosen.id):
            raise Http404('Pengajuan JAD tidak ditemukan.')
        target_dosen = pengajuan.dosen
    else:
        if is_penilai and (is_admin_ctx or request.GET.get('dosen_id') or dosen is None):
            pilih_dosen_mode = True
            dosen_choices = list(
                Dosen.objects.filter(aktif=True)
                .exclude(status_dosen_tetap='Dosen Tidak Tetap')
                .only('id', 'nama_lengkap', 'nidn', 'nuptk', 'jabatan_fungsional', 'homebase_prodi')
                .order_by('nama_lengkap')
            )
            chosen_id = request.POST.get('target_dosen_id') or request.GET.get('dosen_id')
            if chosen_id and str(chosen_id).isdigit():
                target_dosen = get_object_or_404(Dosen, pk=int(chosen_id))
            elif dosen is None and dosen_choices:
                target_dosen = dosen_choices[0]

    jalur_param = (request.GET.get('jalur') or '').upper()
    tujuan_param = (request.GET.get('tujuan') or '').strip()
    valid_tujuan = {choice[0] for choice in PengajuanJAD.JABATAN_TUJUAN_CHOICES}
    can_edit_admin_section = bool(is_admin_user)

    # Pembatasan jenjang tujuan sesuai JAD terakhir dosen (Opsi A) pada portal dosen non-admin
    if not can_edit_admin_section and pengajuan is None and target_dosen is not None:
        allowed_ranks = target_dosen.jenjang_tujuan_tersedia
        if not allowed_ranks:
            messages.info(
                request,
                'Anda sudah menduduki jenjang jabatan akademik tertinggi (Profesor/Guru Besar).',
            )
            return redirect('jad_list')
        if tujuan_param and tujuan_param in valid_tujuan and tujuan_param not in allowed_ranks:
            messages.warning(
                request,
                f'Pengajuan ke {tujuan_param} tidak tersedia karena jabatan akademik Anda saat ini adalah {target_dosen.jabatan_normalisasi}.',
            )
            return redirect('jad_list')
        if jalur_param == 'ASISTEN_AHLI' and 'Asisten Ahli' not in allowed_ranks:
            messages.warning(
                request,
                f'Pengajuan Asisten Ahli tidak tersedia karena jabatan akademik Anda saat ini adalah {target_dosen.jabatan_normalisasi}.',
            )
            return redirect('jad_list')

    is_new = pengajuan is None
    was_lengkap = bool(pengajuan.berkas_admin_lengkap) if pengajuan else False
    old_admin_snapshot = (
        tuple(
            getattr(pengajuan, f, None)
            for f in (PengajuanJAD.ADMIN_TANGGAL_FIELDS + PengajuanJAD.ADMIN_NOMOR_FIELDS)
        )
        if pengajuan
        else None
    )

    form = PengajuanJADForm(
        request.POST or None,
        request.FILES or None,
        instance=pengajuan,
        dosen=target_dosen,
        is_admin=can_edit_admin_section,
    )
    if pengajuan is None and not request.POST:
        allowed_set = set(form.allowed_tujuan) if form.allowed_tujuan is not None else valid_tujuan
        if tujuan_param in allowed_set:
            form.fields['jabatan_tujuan'].initial = tujuan_param
            form.fields['jalur'].initial = 'ASISTEN_AHLI' if tujuan_param == 'Asisten Ahli' else 'LEKTOR_KE_ATAS'
        elif jalur_param in ('ASISTEN_AHLI', 'LEKTOR_KE_ATAS'):
            if jalur_param == 'ASISTEN_AHLI' and 'Asisten Ahli' in allowed_set:
                form.fields['jalur'].initial = 'ASISTEN_AHLI'
                form.fields['jabatan_tujuan'].initial = 'Asisten Ahli'
            elif jalur_param == 'LEKTOR_KE_ATAS':
                lektor_allowed = [j for j in (form.allowed_tujuan or ['Lektor']) if j != 'Asisten Ahli']
                if lektor_allowed:
                    form.fields['jalur'].initial = 'LEKTOR_KE_ATAS'
                    if form.fields['jabatan_tujuan'].initial not in lektor_allowed:
                        form.fields['jabatan_tujuan'].initial = lektor_allowed[0]

    formset = KaryaIlmiahFormSet(
        request.POST or None,
        instance=pengajuan,
        prefix='karya',
    )

    if request.method == 'POST':
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                obj = form.save(commit=False)
                obj.dosen = target_dosen
                if not obj.pk:
                    obj.status = 'DRAFT'
                obj.save()
                form.sync_dosen_profile(target_dosen)
                formset.instance = obj
                karya_objs = formset.save(commit=False)
                for deleted in formset.deleted_objects:
                    deleted.delete()
                for idx, k in enumerate(karya_objs, start=1):
                    k.pengajuan = obj
                    k.urutan = idx
                    k.save()

            now_str = timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M')
            actor_name = (
                dosen.nama_lengkap
                if dosen and not is_admin_user
                else (request.user.get_full_name() or request.user.username)
            )
            new_admin_snapshot = tuple(
                getattr(obj, f, None)
                for f in (PengajuanJAD.ADMIN_TANGGAL_FIELDS + PengajuanJAD.ADMIN_NOMOR_FIELDS)
            )
            admin_berkas_diperbarui = (
                is_admin_user
                and obj.berkas_admin_lengkap
                and (not was_lengkap or new_admin_snapshot != old_admin_snapshot)
            )

            if is_new and not is_admin_user and obj.jalur == 'LEKTOR_KE_ATAS':
                riwayat = list(obj.riwayat_proses or [])
                riwayat.append({
                    'waktu': now_str,
                    'oleh': actor_name,
                    'status': 'Menunggu Admin',
                    'catatan': 'Usulan disimpan dosen. Menunggu pengisian Tanggal Dokumen & Nomor Surat oleh Admin.',
                })
                obj.riwayat_proses = riwayat
                obj.save(update_fields=['riwayat_proses', 'updated_at'])
                kirim_notifikasi(
                    get_admin_users(),
                    kategori='JAD_BARU',
                    judul=f'Pengajuan JAD Baru: {target_dosen.nama_lengkap}',
                    pesan=(
                        f'Usulan {obj.jabatan_asal or "-"} → {obj.jabatan_tujuan} '
                        f'({obj.bidang_ilmu}). Silakan lengkapi Tanggal Dokumen & Nomor Surat.'
                    ),
                    tautan=f'/admin/jad/{obj.id}/',
                )
                messages.success(
                    request,
                    'Pengajuan JAD berhasil disimpan dan notifikasi telah dikirim ke Admin. '
                    '6 berkas Word akan otomatis terbuka setelah Admin melengkapi Tanggal Dokumen & Nomor Surat.',
                )
            elif admin_berkas_diperbarui:
                # Auto-generate 6 berkas Word lengkap ke Arsip saat Admin melengkapi Tanggal & Nomor Surat
                obj_full = (
                    PengajuanJAD.objects.select_related('dosen')
                    .prefetch_related('karya_ilmiah', 'item_pak_prestasi', 'item_konversi_kinerja')
                    .get(pk=obj.pk)
                )
                archived_ok = 0
                for code in LEKTOR_DOC_CODES:
                    try:
                        fname, fbytes = generate_jad_document_bytes(obj_full, code)
                        _archive_jad_file(obj_full, code, fname, fbytes, request.user)
                        archived_ok += 1
                    except Exception:
                        pass

                riwayat = list(obj.riwayat_proses or [])
                riwayat.append({
                    'waktu': now_str,
                    'oleh': actor_name,
                    'status': 'Berkas Lengkap',
                    'catatan': f'Admin melengkapi Tanggal Dokumen & Nomor Surat ({archived_ok} berkas Word otomatis diarsipkan).',
                })
                obj.riwayat_proses = riwayat
                obj.save(update_fields=['riwayat_proses', 'updated_at'])

                if target_dosen.user_id:
                    kirim_notifikasi(
                        target_dosen.user,
                        kategori='JAD_SIAP',
                        judul=f'Berkas JAD {obj.jabatan_tujuan} Siap Diunduh',
                        pesan=(
                            f'Admin telah melengkapi Tanggal Dokumen & Nomor Surat untuk usulan {obj.jabatan_tujuan}. '
                            'Seluruh 6 berkas Word kini siap diunduh.'
                        ),
                        tautan=f'/jad/{obj.id}/',
                    )
                messages.success(
                    request,
                    'Tanggal Dokumen & Nomor Surat berhasil disimpan, 6 berkas Word otomatis diarsipkan, '
                    'dan notifikasi telah dikirim ke Dosen.',
                )
            else:
                messages.success(
                    request,
                    'Data pengajuan JAD berhasil disimpan.',
                )

            url_name = 'admin_jad_detail' if is_admin_ctx else 'jad_detail'
            return redirect(url_name, pengajuan_id=obj.id)

    ctx = {
        **_base_nav_ctx(is_admin_ctx, is_penilai, dosen),
        'form': form,
        'formset': formset,
        'pengajuan': pengajuan,
        'target_dosen': target_dosen,
        'pilih_dosen_mode': pilih_dosen_mode,
        'dosen_choices': dosen_choices,
        'can_edit_admin_section': can_edit_admin_section,
    }
    return render(request, 'skp/jad/form.html', ctx)


def jad_detail(request, pengajuan_id):
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir

    pengajuan = get_object_or_404(
        PengajuanJAD.objects.select_related('dosen', 'diproses_oleh').prefetch_related(
            'karya_ilmiah',
            'item_pak_prestasi',
            'item_konversi_kinerja',
            'dokumen_jad',
        ),
        pk=pengajuan_id,
    )
    if not is_penilai and (dosen is None or pengajuan.dosen_id != dosen.id):
        raise Http404('Pengajuan JAD tidak ditemukan.')

    lektor_docs = [(code, DOC_LABELS[code]) for code in LEKTOR_DOC_CODES]
    aa_docs = [(code, DOC_LABELS[code]) for code in AA_DOC_CODES]
    arsip_dokumen = list(pengajuan.dokumen_jad.all())
    if not is_penilai:
        arsip_dokumen = [d for d in arsip_dokumen if d.jenis_dokumen not in AA_DOC_CODES]

    bisa_download_aa = pengajuan.jalur == 'ASISTEN_AHLI' and bool(is_penilai)
    bisa_unduh_lektor = bool(is_penilai or pengajuan.berkas_admin_lengkap)
    bisa_unduh_sk_pdf_user = pengajuan.sk_aa_bisa_diunduh_user
    bisa_edit_dokumen_aa = pengajuan.jalur == 'ASISTEN_AHLI' and (
        is_admin_user or pengajuan.status in ('DRAFT', 'REVISI')
    )
    upload_aa_form = UploadDokumenAAForm(instance=pengajuan) if pengajuan.jalur == 'ASISTEN_AHLI' else None

    ctx = {
        **_base_nav_ctx(is_admin_ctx, is_penilai, dosen),
        'is_admin_user': is_admin_user,
        'pengajuan': pengajuan,
        'target_dosen': pengajuan.dosen,
        'karya_list': list(pengajuan.karya_ilmiah.all()),
        'pak_list': list(pengajuan.item_pak_prestasi.all()),
        'konversi_list': list(pengajuan.item_konversi_kinerja.all()),
        'lektor_docs': lektor_docs,
        'aa_docs': aa_docs,
        'berkas_admin_lengkap': pengajuan.berkas_admin_lengkap,
        'bisa_unduh_lektor': bisa_unduh_lektor,
        'bisa_download_aa': bisa_download_aa,
        'bisa_unduh_sk_pdf_user': bisa_unduh_sk_pdf_user,
        'bisa_edit_dokumen_aa': bisa_edit_dokumen_aa,
        'upload_aa_form': upload_aa_form,
        'aa_dokumen_drive_list': pengajuan.aa_dokumen_drive_list if pengajuan.jalur == 'ASISTEN_AHLI' else [],
        'arsip_dokumen': arsip_dokumen,
    }
    return render(request, 'skp/jad/detail.html', ctx)


@require_POST
def jad_upload_dokumen_aa(request, pengajuan_id):
    """Menyimpan 7 Link Google Drive dokumen pengajuan (6 draft + SKP) khusus jalur Asisten Ahli."""
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir

    pengajuan = get_object_or_404(PengajuanJAD, pk=pengajuan_id)
    if not is_penilai and (dosen is None or pengajuan.dosen_id != dosen.id):
        raise Http404('Pengajuan JAD tidak ditemukan.')

    url_name = 'admin_jad_detail' if is_admin_ctx else 'jad_detail'
    if pengajuan.jalur != 'ASISTEN_AHLI':
        messages.info(request, 'Upload 7 link dokumen pengajuan khusus untuk jalur Tenaga Pengajar ke Asisten Ahli.')
        return redirect(url_name, pengajuan_id=pengajuan.id)

    if not is_admin_user and pengajuan.status not in ('DRAFT', 'REVISI'):
        messages.warning(request, 'Dokumen pengajuan hanya dapat diubah saat status masih Draft atau Revisi.')
        return redirect(url_name, pengajuan_id=pengajuan.id)

    form = UploadDokumenAAForm(request.POST, instance=pengajuan)
    if form.is_valid():
        form.save()
        terisi = pengajuan.aa_dokumen_drive_terisi_count
        total = len(PengajuanJAD.AA_DOKUMEN_DRIVE_FIELDS)
        if pengajuan.aa_dokumen_drive_lengkap:
            messages.success(
                request,
                f'Seluruh {total}/{total} Link Google Drive dokumen pengajuan AA berhasil disimpan. '
                'Anda sekarang dapat menekan tombol "Ajukan Sekarang".',
            )
        else:
            messages.success(
                request,
                f'Link Google Drive tersimpan ({terisi}/{total} dokumen terisi). '
                'Lengkapi seluruh 7 dokumen (6 draft + SKP) sebelum mengajukan ke Tim Penilai.',
            )
    else:
        err_msgs = []
        for errs in form.errors.values():
            err_msgs.extend(errs)
        messages.error(request, 'Gagal menyimpan link Drive: ' + ' '.join(err_msgs))

    return redirect(url_name, pengajuan_id=pengajuan.id)


@require_POST
def jad_submit_aa(request, pengajuan_id):
    """Dosen mengajukan permohonan Asisten Ahli ke 4 akun Tim Validator & Asesor (wajib 7 link Drive lengkap)."""
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir

    pengajuan = get_object_or_404(PengajuanJAD, pk=pengajuan_id)
    if not is_penilai and (dosen is None or pengajuan.dosen_id != dosen.id):
        raise Http404('Pengajuan JAD tidak ditemukan.')

    url_name = 'admin_jad_detail' if is_admin_ctx else 'jad_detail'
    if pengajuan.jalur != 'ASISTEN_AHLI':
        messages.info(request, 'Jalur Lektor ke Atas langsung dapat di-generate berkas Word-nya untuk JAD PDDIKTI.')
    elif not pengajuan.aa_dokumen_drive_lengkap:
        kurang = pengajuan.aa_dokumen_drive_kurang
        messages.error(
            request,
            f'Pengajuan belum dapat dikirim. Lengkapi seluruh 7 Link Google Drive (6 draft + SKP) terlebih dahulu. '
            f'Belum diisi ({len(kurang)}): ' + ', '.join(kurang),
        )
        return redirect(url_name, pengajuan_id=pengajuan.id)
    else:
        pengajuan.status = 'DIAJUKAN'
        riwayat = list(pengajuan.riwayat_proses or [])
        actor_name = dosen.nama_lengkap if dosen else (request.user.get_full_name() or request.user.username)
        riwayat.append({
            'waktu': timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M'),
            'oleh': actor_name,
            'status': 'Diajukan',
            'catatan': 'Pengajuan Asisten Ahli dikirim ke Tim Validator & Asesor.',
        })
        pengajuan.riwayat_proses = riwayat
        pengajuan.save(update_fields=['status', 'riwayat_proses', 'updated_at'])
        kirim_notifikasi(
            get_admin_users(),
            kategori='AA_DIAJUKAN',
            judul=f'Pengajuan Asisten Ahli: {pengajuan.dosen.nama_lengkap}',
            pesan=f'Pengajuan AA ({pengajuan.bidang_ilmu}) telah dikirim dan menunggu validasi/penilaian.',
            tautan=f'/admin/jad/{pengajuan.id}/nilai-aa/',
        )
        kirim_notifikasi(
            get_penilai_non_admin_users(),
            kategori='AA_DIAJUKAN',
            judul=f'Pengajuan Asisten Ahli: {pengajuan.dosen.nama_lengkap}',
            pesan=f'Pengajuan AA ({pengajuan.bidang_ilmu}) telah dikirim dan menunggu validasi/penilaian.',
            tautan=f'/jad/panel-aa/{pengajuan.id}/',
        )
        messages.success(request, 'Pengajuan Asisten Ahli berhasil dikirim ke Tim Validator & Asesor.')

    url_name = 'admin_jad_detail' if is_admin_ctx else 'jad_detail'
    return redirect(url_name, pengajuan_id=pengajuan.id)


@require_POST
def jad_delete(request, pengajuan_id):
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir

    pengajuan = get_object_or_404(PengajuanJAD, pk=pengajuan_id)
    if not is_penilai and (dosen is None or pengajuan.dosen_id != dosen.id):
        raise Http404('Pengajuan JAD tidak ditemukan.')
    if not is_penilai and pengajuan.status != 'DRAFT':
        messages.error(
            request,
            'Pengajuan yang sudah diajukan tidak dapat dihapus. Penghapusan hanya diperbolehkan saat status masih Draft.',
        )
        return redirect('jad_detail', pengajuan_id=pengajuan.id)

    pengajuan.delete()
    messages.success(request, 'Data pengajuan JAD berhasil dihapus.')

    next_url = (request.POST.get('next') or '').strip()
    if next_url.startswith('/') and not next_url.startswith('//'):
        return redirect(next_url)
    return redirect('admin_jad_panel_aa' if is_admin_ctx else 'jad_list')


@require_POST
def jad_generate_doc(request, pengajuan_id, jenis_dokumen):
    """Generate satu dokumen Word (.docx), arsipkan ke DokumenJAD, dan unduh."""
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir

    pengajuan = get_object_or_404(
        PengajuanJAD.objects.select_related('dosen').prefetch_related(
            'karya_ilmiah', 'item_pak_prestasi', 'item_konversi_kinerja'
        ),
        pk=pengajuan_id,
    )
    if not is_penilai and (dosen is None or pengajuan.dosen_id != dosen.id):
        raise Http404('Pengajuan JAD tidak ditemukan.')

    code = jenis_dokumen.upper()
    if code not in DOC_LABELS:
        raise Http404('Jenis dokumen tidak valid.')
    if code in AA_DOC_CODES and not is_penilai:
        messages.error(request, 'Dokumen format penilaian & SK Asisten Ahli hanya dapat diakses dan diunduh oleh Admin & Tim Penilai AA.')
        return redirect('jad_detail', pengajuan_id=pengajuan.id)
    if code in LEKTOR_DOC_CODES and not is_penilai and not pengajuan.berkas_admin_lengkap:
        messages.warning(
            request,
            'Berkas pengusulan JAD belum dapat diunduh sebelum Admin melengkapi Tanggal Dokumen & Nomor Surat.',
        )
        return redirect('jad_detail', pengajuan_id=pengajuan.id)

    filename, data = generate_jad_document_bytes(pengajuan, code)
    _archive_jad_file(pengajuan, code, filename, data, request.user)

    resp = HttpResponse(
        data,
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp


@require_POST
def jad_generate_bundle(request, pengajuan_id, paket):
    """Generate paket dokumen (6 berkas Lektor+ atau 4 berkas AA) ke ZIP dan arsipkan semua .docx."""
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir

    pengajuan = get_object_or_404(
        PengajuanJAD.objects.select_related('dosen').prefetch_related(
            'karya_ilmiah', 'item_pak_prestasi', 'item_konversi_kinerja'
        ),
        pk=pengajuan_id,
    )
    if not is_penilai and (dosen is None or pengajuan.dosen_id != dosen.id):
        raise Http404('Pengajuan JAD tidak ditemukan.')

    if paket == 'lektor':
        if not is_penilai and not pengajuan.berkas_admin_lengkap:
            messages.warning(
                request,
                'Berkas pengusulan JAD belum dapat diunduh sebelum Admin melengkapi Tanggal Dokumen & Nomor Surat.',
            )
            return redirect('jad_detail', pengajuan_id=pengajuan.id)
        codes = LEKTOR_DOC_CODES
    elif paket == 'aa':
        if not is_penilai:
            messages.error(request, 'Paket dokumen format penilaian & SK Asisten Ahli hanya dapat diakses dan diunduh oleh Admin & Tim Penilai AA.')
            return redirect('jad_detail', pengajuan_id=pengajuan.id)
        codes = AA_DOC_CODES
    elif paket == 'semua':
        codes = LEKTOR_DOC_CODES + (AA_DOC_CODES if (pengajuan.jalur == 'ASISTEN_AHLI' and is_penilai) else ())
    else:
        raise Http404('Paket dokumen tidak dikenali.')

    zip_name, zip_bytes, files_generated = generate_jad_bundle_zip(pengajuan, codes)
    for code, fname, fbytes in files_generated:
        _archive_jad_file(pengajuan, code, fname, fbytes, request.user)

    resp = HttpResponse(zip_bytes, content_type='application/zip')
    resp['Content-Disposition'] = f'attachment; filename="{zip_name}"'
    return resp


def jad_unduh_arsip(request, dokumen_id):
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir

    dok = get_object_or_404(
        DokumenJAD.objects.select_related('dosen', 'pengajuan').prefetch_related(
            'pengajuan__karya_ilmiah',
            'pengajuan__item_pak_prestasi',
            'pengajuan__item_konversi_kinerja',
        ),
        pk=dokumen_id,
    )
    if dok.jenis_dokumen in AA_DOC_CODES and not is_penilai:
        raise Http404('Arsip dokumen tidak ditemukan.')
    if dok.jenis_dokumen in LEKTOR_DOC_CODES and not is_penilai and not dok.pengajuan.berkas_admin_lengkap:
        raise Http404('Berkas belum tersedia sebelum Admin melengkapi Tanggal & Nomor Surat.')
    if not is_penilai and (dosen is None or dok.dosen_id != dosen.id):
        raise Http404('Arsip dokumen tidak ditemukan.')

    # Generate Word langsung on-the-fly di memori (tanpa bergantung pada file fisik storage)
    filename, data = generate_jad_document_bytes(dok.pengajuan, dok.jenis_dokumen)
    resp = HttpResponse(
        data,
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )
    resp['Content-Disposition'] = f'attachment; filename="{dok.nama_file or filename}"'
    return resp


def jad_unduh_sk_aa_pdf(request, pengajuan_id):
    """
    Akses SK Asisten Ahli (Link Google Drive atau fallback PDF lama).
    Admin/Penilai dapat membuka kapan saja; dosen pengusul hanya dapat mengakses
    setelah status pengajuan = SK_TERBIT.
    """
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir

    pengajuan = get_object_or_404(PengajuanJAD.objects.select_related('dosen'), pk=pengajuan_id)
    if pengajuan.jalur != 'ASISTEN_AHLI' or not (pengajuan.sk_aa_link_tersedia or pengajuan.file_sk_aa_pdf):
        raise Http404('SK Asisten Ahli belum tersedia.')

    if not is_admin_user:
        is_owner = dosen is not None and pengajuan.dosen_id == dosen.id
        if not is_owner or pengajuan.status != 'SK_TERBIT':
            raise Http404('SK Asisten Ahli belum tersedia untuk diakses.')

    if pengajuan.sk_aa_link_tersedia:
        return redirect(pengajuan.link_drive_sk_aa)

    try:
        file_handle = pengajuan.file_sk_aa_pdf.open('rb')
    except (FileNotFoundError, OSError):
        raise Http404('File SK Asisten Ahli tidak ditemukan di penyimpanan.')

    download_name = f'SK_Asisten_Ahli_{_safe_filename(pengajuan.dosen.nama_lengkap)}.pdf'
    return FileResponse(
        file_handle,
        as_attachment=True,
        filename=download_name,
        content_type='application/pdf',
    )


# ==========================================
# PANEL VALIDATOR & ASESOR ASISTEN AHLI (4 AKUN)
# ==========================================

def jad_panel_aa(request):
    """Dashboard terpadu bagi 4 akun Validator & Asesor AA (Admin, Dede Sukmawan, Dr. Samsul Pahmi, Dr. Kurniawan)."""
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir
    if not is_penilai:
        messages.error(request, 'Halaman ini khusus untuk Tim Validator & Asesor Asisten Ahli.')
        return redirect('jad_list')

    tab = request.GET.get('tab', 'aa')
    q = (request.GET.get('q') or '').strip().lower()

    qs = PengajuanJAD.objects.select_related('dosen', 'diproses_oleh').order_by('-updated_at', '-id')
    all_items = list(qs)

    aa_items = [x for x in all_items if x.jalur == 'ASISTEN_AHLI']
    lektor_items = [x for x in all_items if x.jalur == 'LEKTOR_KE_ATAS']

    if tab == 'lektor':
        shown = lektor_items
    elif tab == 'semua':
        shown = all_items
    else:
        tab = 'aa'
        shown = aa_items

    if q:
        shown = [
            x for x in shown
            if q in (x.dosen.nama_lengkap or '').lower()
            or q in (x.dosen.nidn or '').lower()
            or q in (x.dosen.nuptk or '').lower()
            or q in (x.bidang_ilmu or '').lower()
            or q in (x.prodi or '').lower()
        ]

    stats = {
        'total_aa': len(aa_items),
        'menunggu_aa': sum(1 for x in aa_items if x.status in ('DIAJUKAN', 'REVISI', 'DISETUJUI')),
        'sk_terbit_aa': sum(1 for x in aa_items if x.status == 'SK_TERBIT'),
        'total_lektor': len(lektor_items),
    }

    tim_penilai = list(
        Dosen.objects.filter(is_tim_penilai_aa=True)
        .only('nama_lengkap', 'nidn', 'jabatan_fungsional')
        .order_by('nama_lengkap')
    )

    ctx = {
        **_base_nav_ctx(is_admin_ctx, is_penilai, dosen),
        'tab': tab,
        'q': request.GET.get('q') or '',
        'pengajuan_list': shown,
        'stats': stats,
        'tim_penilai': tim_penilai,
    }
    return render(request, 'skp/jad/panel_aa.html', ctx)


def jad_nilai_aa(request, pengajuan_id):
    """Halaman validasi, input PAK Prestasi, Konversi Predikat Kinerja, Akumulasi AK, dan penerbitan SK AA."""
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir
    if not is_penilai:
        messages.error(request, 'Anda tidak memiliki akses ke halaman penilaian Asisten Ahli.')
        return redirect('jad_list')

    pengajuan = get_object_or_404(
        PengajuanJAD.objects.select_related('dosen', 'diproses_oleh').prefetch_related(
            'karya_ilmiah', 'item_pak_prestasi', 'item_konversi_kinerja', 'dokumen_jad'
        ),
        pk=pengajuan_id,
    )

    if not request.POST:
        today = date.today()
        initial_dates = {}
        for f in ('tanggal_pak_prestasi', 'tanggal_konversi_ak', 'tanggal_akumulasi_ak', 'tanggal_sk_rektor', 'tanggal_ba_senat'):
            if getattr(pengajuan, f) is None:
                initial_dates[f] = today
        if pengajuan.tmt_sk_aa is None:
            initial_dates['tmt_sk_aa'] = date(today.year, today.month, 1)
    else:
        initial_dates = None

    form = PenilaianAAForm(
        request.POST or None,
        request.FILES or None,
        instance=pengajuan,
        initial=initial_dates,
        is_admin=bool(is_admin_user),
    )
    pak_formset = PAKPrestasiFormSet(request.POST or None, instance=pengajuan, prefix='pak')
    konv_formset = KonversiKinerjaFormSet(request.POST or None, instance=pengajuan, prefix='konv')

    if request.method == 'POST':
        if form.is_valid() and pak_formset.is_valid() and konv_formset.is_valid():
            old_status = pengajuan.status
            old_catatan = pengajuan.catatan_penilai
            had_sk_doc = bool(pengajuan.sk_aa_link_tersedia or pengajuan.file_sk_aa_pdf)

            with transaction.atomic():
                obj = form.save(commit=False)
                obj.diproses_oleh = request.user
                obj.diproses_pada = timezone.now()

                actor_name = (
                    dosen.nama_lengkap
                    if dosen
                    else (request.user.get_full_name() or request.user.username)
                )
                riwayat = list(obj.riwayat_proses or [])
                riwayat.append({
                    'waktu': timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M'),
                    'oleh': actor_name,
                    'status': obj.get_status_display(),
                    'catatan': (obj.catatan_penilai or 'Pembaruan validasi/penilaian Asisten Ahli.').strip()[:300],
                })
                obj.riwayat_proses = riwayat
                obj.save()

                pak_formset.save()
                konv_formset.save()

                # Jika status SK Terbit & sinkronisasi diaktifkan -> update Jabatan & TMT JAD dosen otomatis
                if obj.status == 'SK_TERBIT' and form.cleaned_data.get('sinkron_profil_sk'):
                    d = obj.dosen
                    d.jabatan_fungsional = 'Asisten Ahli'
                    if obj.tmt_sk_aa:
                        d.tmt_jabatan_fungsional = obj.tmt_sk_aa
                    d.save(update_fields=['jabatan_fungsional', 'tmt_jabatan_fungsional', 'updated_at'])

            if obj.dosen.user_id and (
                obj.status != old_status
                or obj.catatan_penilai != old_catatan
                or ((obj.sk_aa_link_tersedia or bool(obj.file_sk_aa_pdf)) and not had_sk_doc)
            ):
                if obj.status == 'REVISI':
                    n_judul = 'Pengajuan Asisten Ahli Perlu Revisi'
                    n_pesan = (
                        f'Catatan penilai: {obj.catatan_penilai}'
                        if obj.catatan_penilai
                        else 'Silakan periksa kembali kelengkapan pengajuan Asisten Ahli Anda.'
                    )
                elif obj.status == 'DISETUJUI':
                    n_judul = 'Pengajuan Asisten Ahli Disetujui'
                    n_pesan = 'Pengajuan Asisten Ahli Anda telah disetujui Tim Penilai dan menunggu penerbitan SK Rektor.'
                elif obj.status == 'SK_TERBIT':
                    n_judul = 'SK Asisten Ahli Telah Terbit!'
                    n_pesan = (
                        'Selamat! SK Asisten Ahli Anda sudah terbit dan tautan SK Google Drive siap dibuka di halaman detail.'
                        if (obj.sk_aa_link_tersedia or obj.file_sk_aa_pdf)
                        else 'Selamat! Status pengajuan Asisten Ahli Anda telah menjadi SK Terbit.'
                    )
                else:
                    n_judul = f'Status Asisten Ahli: {obj.get_status_display()}'
                    n_pesan = obj.catatan_penilai or 'Terdapat pembaruan pada pengajuan Asisten Ahli Anda.'

                kirim_notifikasi(
                    obj.dosen.user,
                    kategori='AA_STATUS',
                    judul=n_judul,
                    pesan=n_pesan,
                    tautan=f'/jad/{obj.id}/',
                )

            messages.success(
                request,
                f'Penilaian & status ({obj.get_status_display()}) berhasil disimpan. Dokumen Word siap di-generate.',
            )
            url_name = 'admin_jad_nilai_aa' if is_admin_ctx else 'jad_nilai_aa'
            return redirect(url_name, pengajuan_id=pengajuan.id)

    arsip_nilai = list(pengajuan.dokumen_jad.all())

    ctx = {
        **_base_nav_ctx(is_admin_ctx, is_penilai, dosen),
        'is_admin_user': is_admin_user,
        'pengajuan': pengajuan,
        'target_dosen': pengajuan.dosen,
        'form': form,
        'pak_formset': pak_formset,
        'konv_formset': konv_formset,
        'aa_docs': [(c, DOC_LABELS[c]) for c in AA_DOC_CODES],
        'lektor_docs': [(c, DOC_LABELS[c]) for c in LEKTOR_DOC_CODES],
        'karya_list': list(pengajuan.karya_ilmiah.all()),
        'arsip_dokumen': arsip_nilai,
    }
    return render(request, 'skp/jad/nilai_aa.html', ctx)


# ==========================================
# VISUALISASI PIE CHART INTERAKTIF & MONITORING 2 TAHUN TMT JAD
# ==========================================

def jad_visualisasi(request):
    """
    Visualisasi persentase Jabatan Akademik Dosen (Pie Chart interaktif yang bisa diklik)
    + daftar dosen lengkap dengan pengingat aturan 2 tahun dari TMT Jabatan Fungsional.
    """
    dosen, is_penilai, is_admin_user, is_admin_ctx, redir = _actor_context(request)
    if redir:
        return redir
    if not is_penilai:
        messages.error(request, 'Halaman visualisasi data seluruh dosen khusus untuk Admin & Tim Penilai JAD.')
        return redirect('dashboard')

    all_dosen = list(
        Dosen.objects.filter(aktif=True)
        .exclude(status_dosen_tetap='Dosen Tidak Tetap')
        .only(
            'id', 'nama_lengkap', 'nidn', 'nuptk', 'nip',
            'homebase_prodi', 'pangkat_golongan', 'status_dosen_tetap',
            'jabatan_fungsional', 'tmt_jabatan_fungsional',
        )
        .order_by('nama_lengkap')
    )

    counts = {j: 0 for j in Dosen.JABATAN_URUTAN}
    dosen_rows = []
    memenuhi_count = 0
    mendekati_count = 0
    tanpa_tmt_count = 0
    year_additions = {}
    jafung_tanpa_tmt = 0

    for d in all_dosen:
        info = d.info_kenaikan_jad
        jab = info['jabatan_saat_ini']
        counts[jab] = counts.get(jab, 0) + 1

        if jab != 'Tenaga Pengajar':
            if d.tmt_jabatan_fungsional:
                yr = d.tmt_jabatan_fungsional.year
                year_additions[yr] = year_additions.get(yr, 0) + 1
            else:
                jafung_tanpa_tmt += 1

        if info['status_kode'] == 'MEMENUHI':
            memenuhi_count += 1
        elif info['status_kode'] == 'MENDEKATI':
            mendekati_count += 1
        elif info['status_kode'] == 'BELUM_ADA_TMT':
            tanpa_tmt_count += 1

        dosen_rows.append({
            'id': d.id,
            'nama': d.nama_lengkap,
            'identitas': d.nidn or d.nuptk or d.nip or '-',
            'prodi': d.homebase_prodi or '-',
            'pangkat': d.pangkat_golongan or '-',
            'jabatan': jab,
            'jabatan_berikutnya': info['jabatan_berikutnya'] or '-',
            'tmt_jad': d.tmt_jabatan_fungsional.strftime('%d %b %Y') if d.tmt_jabatan_fungsional else '-',
            'tmt_jad_iso': d.tmt_jabatan_fungsional.isoformat() if d.tmt_jabatan_fungsional else '',
            'tmt_year': d.tmt_jabatan_fungsional.year if d.tmt_jabatan_fungsional else None,
            'target_2th': info['target_tanggal'].strftime('%d %b %Y') if info['target_tanggal'] else '-',
            'status_kode': info['status_kode'],
            'status_label': info['status_label'],
            'badge_class': info['badge_class'],
            'edit_url': f'/admin/skp/dosen/{d.id}/change/',
        })

    total_dosen = len(all_dosen)
    sudah_jafung = total_dosen - counts.get('Tenaga Pengajar', 0)
    persen_jafung = round((sudah_jafung / total_dosen) * 100, 1) if total_dosen else 0

    chart_data = []
    for j in Dosen.JABATAN_URUTAN:
        cnt = counts[j]
        pct = round((cnt / total_dosen) * 100, 1) if total_dosen else 0
        chart_data.append({
            'label': j,
            'count': cnt,
            'percent': pct,
            'color': PIE_COLORS[j],
        })

    # Perhitungan otomatis tren perbandingan persentase kenaikan JAD dari tahun ke tahun
    current_year = date.today().year
    trend_data = []
    if year_additions:
        min_data_year = min(year_additions.keys())
        max_data_year = max(max(year_additions.keys()), current_year)
        start_year = max(min_data_year, 2016) if (max_data_year - min_data_year) > 12 else min_data_year
        baseline_before = sum(cnt for yr, cnt in year_additions.items() if yr < start_year)
        running_kumulatif = baseline_before

        for yr in range(start_year, max_data_year + 1):
            prev_kum = running_kumulatif
            baru = year_additions.get(yr, 0)
            running_kumulatif += baru
            pct_kumulatif = round((running_kumulatif / total_dosen) * 100, 1) if total_dosen else 0.0
            pct_tambah = round((baru / total_dosen) * 100, 1) if total_dosen else 0.0
            yoy_pct = round((baru / prev_kum) * 100, 1) if prev_kum > 0 else (100.0 if baru > 0 else 0.0)
            trend_data.append({
                'year': yr,
                'baru': baru,
                'kumulatif': running_kumulatif,
                'percent_kumulatif': pct_kumulatif,
                'percent_kenaikan': pct_tambah,
                'yoy_growth': yoy_pct,
            })
    else:
        trend_data.append({
            'year': current_year,
            'baru': 0,
            'kumulatif': 0,
            'percent_kumulatif': 0.0,
            'percent_kenaikan': 0.0,
            'yoy_growth': 0.0,
        })

    peak_year_row = max(trend_data, key=lambda x: x['baru']) if trend_data else None
    latest_row = trend_data[-1] if trend_data else None

    ctx = {
        **_base_nav_ctx(is_admin_ctx, is_penilai, dosen),
        'total_dosen': total_dosen,
        'sudah_jafung': sudah_jafung,
        'persen_jafung': persen_jafung,
        'memenuhi_count': memenuhi_count,
        'mendekati_count': mendekati_count,
        'tanpa_tmt_count': tanpa_tmt_count,
        'chart_data': chart_data,
        'chart_data_json': json.dumps(chart_data),
        'trend_data': trend_data,
        'trend_data_json': json.dumps(trend_data),
        'peak_year_row': peak_year_row,
        'latest_row': latest_row,
        'jafung_tanpa_tmt': jafung_tanpa_tmt,
        'dosen_rows_json': json.dumps(dosen_rows),
        'can_edit_admin': is_admin_user,
    }
    return render(request, 'skp/jad/visualisasi.html', ctx)
