
from datetime import date

from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.contrib import messages
from django.utils.dateparse import parse_date

from skp.models import Dosen, PeriodeSKP


def login_dosen(request):
    if request.user.is_authenticated:
        dosen = getattr(request.user, "data_dosen", None)

        if dosen and dosen.wajib_ganti_password:
            return redirect("ganti_password")

        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None and user.is_active:
            dosen = getattr(user, "data_dosen", None)

            if dosen is None or not dosen.aktif:
                messages.error(
                    request,
                    "Data dosen tidak ditemukan atau akun tidak aktif."
                )
                return render(request, "skp/login.html")

            login(request, user)

            if dosen.wajib_ganti_password:
                return redirect("ganti_password")

            return redirect("dashboard")

        messages.error(
            request,
            "NIP atau password yang Anda masukkan salah."
        )

    return render(request, "skp/login.html")


@login_required(login_url="login")
def ganti_password(request):
    dosen = getattr(request.user, "data_dosen", None)

    if dosen is None:
        logout(request)
        messages.error(request, "Data dosen tidak ditemukan.")
        return redirect("login")

    if not dosen.wajib_ganti_password:
        return redirect("dashboard")

    if request.method == "POST":
        password_baru = request.POST.get("password_baru", "")
        konfirmasi_password = request.POST.get(
            "konfirmasi_password", ""
        )

        if password_baru != konfirmasi_password:
            messages.error(
                request,
                "Konfirmasi password tidak sesuai."
            )
            return render(request, "skp/ganti_password.html")

        try:
            validate_password(password_baru, user=request.user)

            request.user.set_password(password_baru)
            request.user.save()

            dosen.wajib_ganti_password = False
            dosen.save()

            update_session_auth_hash(request, request.user)

            messages.success(
                request,
                "Password berhasil diperbarui."
            )

            return redirect("dashboard")

        except ValidationError as error:
            for pesan in error.messages:
                messages.error(request, pesan)

    return render(request, "skp/ganti_password.html")


@login_required(login_url="login")
def dashboard(request):
    dosen = getattr(request.user, "data_dosen", None)

    if dosen is None or not dosen.aktif:
        logout(request)
        messages.error(request, "Akses akun dosen tidak tersedia.")
        return redirect("login")

    if dosen.wajib_ganti_password:
        return redirect("ganti_password")

    periode_skp = PeriodeSKP.objects.filter(
        dosen=dosen
    ).order_by("-tahun", "tanggal_mulai")

    context = {
        "dosen": dosen,
        "periode_skp": periode_skp,
    }

    return render(request, "skp/dashboard.html", context)


@login_required(login_url="login")
def profil_dosen(request):
    dosen = getattr(request.user, "data_dosen", None)

    if dosen is None or not dosen.aktif:
        logout(request)
        messages.error(request, "Data dosen tidak ditemukan.")
        return redirect("login")

    if dosen.wajib_ganti_password:
        return redirect("ganti_password")

    if request.method == "POST":
        tmt_input = request.POST.get("tmt", "").strip()
        tmt = parse_date(tmt_input)

        if not tmt:
            messages.error(
                request,
                "TMT wajib diisi dengan benar."
            )

        elif tmt > date.today():
            messages.error(
                request,
                "TMT tidak boleh melebihi hari ini."
            )

        else:
            dosen.tmt = tmt
            dosen.save()

            # Membuat periode SKP secara otomatis berdasarkan TMT.
            dosen.buat_periode_skp_otomatis()

            messages.success(
                request,
                "TMT berhasil disimpan dan periode SKP berhasil dibuat."
            )

            return redirect("profil_dosen")

    return render(
        request,
        "skp/profil.html",
        {
            "dosen": dosen,
            "today": date.today(),
        }
    )


@login_required(login_url="login")
def periode_skp(request):
    dosen = getattr(request.user, "data_dosen", None)

    if dosen is None or not dosen.aktif:
        logout(request)
        messages.error(request, "Data dosen tidak ditemukan.")
        return redirect("login")

    if dosen.wajib_ganti_password:
        return redirect("ganti_password")

    daftar_periode = PeriodeSKP.objects.filter(
        dosen=dosen
    ).order_by("-tahun", "tanggal_mulai")

    return render(
        request,
        "skp/periode.html",
        {
            "dosen": dosen,
            "periode_skp": daftar_periode,
        }
    )


def logout_dosen(request):
    if request.method == "POST":
        logout(request)

    return redirect("login")
