import json
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.models import User
from django.forms.models import model_to_dict
from django.http import JsonResponse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from cart.reports import get_seller_report
from .models import Profile
from .serializers import ProfileSerializer
from rest_framework.authtoken.models import Token

def _parse_request_data(request):
    """Membaca payload JSON maupun form-data secara seragam."""
    if request.content_type and "application/json" in request.content_type:
        try:
            return json.loads(request.body)
        except json.JSONDecodeError:
            return {}
    return request.POST


def _serialize_value(val):
    """Mengonversi tipe data Python/Django agar aman di-JSON-kan."""
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if is_dataclass(val) and not isinstance(val, type):
        serialized = {
            item.name: _serialize_value(getattr(val, item.name))
            for item in fields(val)
        }
        for name in (
            "amount_display",
            "status_slug",
            "total_earnings_display",
            "monthly_bars",
            "has_data",
        ):
            if isinstance(getattr(type(val), name, None), property):
                serialized[name] = _serialize_value(getattr(val, name))
        return serialized
    if hasattr(val, "url"):
        return val.url if val else None
    if hasattr(val, "pk"):
        return {
            "id": val.pk,
            "name": getattr(val, "name", getattr(val, "title", str(val))),
        }
    if isinstance(val, dict):
        return {k: _serialize_value(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_serialize_value(v) for v in val]
    return val


@api_view(["POST"])
@permission_classes([AllowAny])
def api_signup(request):
    data = _parse_request_data(request)
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    email = (data.get("email") or "").strip()
    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    role = (data.get("role") or Profile.Role.BUYER).strip().lower()
    shop_name = (data.get("shop_name") or "").strip()
    shop_description = (data.get("shop_description") or "").strip()

    if not username or not password:
        return JsonResponse(
            {"status": False, "message": "Username dan password wajib diisi."},
            status=400,
        )

    if User.objects.filter(username__iexact=username).exists():
        return JsonResponse(
            {"status": False, "message": "Username sudah digunakan."},
            status=400,
        )

    if role not in (Profile.Role.BUYER, Profile.Role.SELLER):
        role = Profile.Role.BUYER

    if role == Profile.Role.SELLER and not shop_name:
        return JsonResponse(
            {"status": False, "message": "Nama toko wajib diisi untuk akun Seller."},
            status=400,
        )

    user = User.objects.create_user(
        username=username,
        password=password,
        email=email,
        first_name=first_name,
        last_name=last_name,
    )

    profile, _ = Profile.objects.get_or_create(user=user)
    profile.role = role
    if role == Profile.Role.SELLER:
        profile.shop_name = shop_name
        profile.shop_description = shop_description
    profile.save()

    # Buat DRF Token untuk Flutter & login session jika diakses dari web
    token, _ = Token.objects.get_or_create(user=user)
    login(request, user)

    return JsonResponse(
        {
            "status": True,
            "message": "Akun berhasil dibuat!",
            "token": token.key,
            "username": user.username,
            "profile": ProfileSerializer(profile).data,
        },
        status=201,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def api_login(request):
    data = _parse_request_data(request)
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    user = authenticate(request, username=username, password=password)
    if user is None:
        return JsonResponse(
            {"status": False, "message": "Username atau password salah."},
            status=401,
        )

    if not user.is_active:
        return JsonResponse(
            {"status": False, "message": "Akun dinonaktifkan."},
            status=403,
        )

    token, _ = Token.objects.get_or_create(user=user)
    login(request, user)
    profile, _ = Profile.objects.get_or_create(user=user)

    return JsonResponse(
        {
            "status": True,
            "message": "Login berhasil!",
            "token": token.key,
            "token": token.key,
            "username": user.username,
            "profile": ProfileSerializer(profile).data,
        },
        status=200,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def api_logout(request):
    # Hapus DRF token jika request datang menggunakan TokenAuthentication
    if request.auth is not None:
        request.auth.delete()
    logout(request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET", "POST", "PATCH"])
@permission_classes([IsAuthenticated])
def api_profile(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)

    if request.method == "GET":
        return JsonResponse(
            {
                "status": True,
                "profile": ProfileSerializer(profile).data,
            },
            status=200,
        )

    data = _parse_request_data(request)
    serializer = ProfileSerializer(profile, data=data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return JsonResponse(
            {
                "status": True,
                "message": "Profil berhasil diperbarui!",
                "profile": serializer.data,
            },
            status=200,
        )

    return JsonResponse(
        {
            "status": False,
            "message": "Data tidak valid.",
            "errors": serializer.errors,
        },
        status=400,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def api_change_password(request):
    data = _parse_request_data(request)
    old_password = data.get("old_password") or ""
    new_password1 = data.get("new_password1") or ""
    new_password2 = data.get("new_password2") or ""

    if not request.user.check_password(old_password):
        return JsonResponse(
            {"status": False, "message": "Password lama tidak sesuai."},
            status=400,
        )

    if not new_password1 or new_password1 != new_password2:
        return JsonResponse(
            {"status": False, "message": "Konfirmasi password baru tidak cocok."},
            status=400,
        )

    if old_password == new_password1:
        return JsonResponse(
            {"status": False, "message": "Masukkan password yang berbeda."},
            status=400,
        )

    request.user.set_password(new_password1)
    request.user.save()
    update_session_auth_hash(request, request.user)

    # Regenerate token agar sesi lama tidak valid lagi
    Token.objects.filter(user=request.user).delete()
    new_token = Token.objects.create(user=request.user)

    return JsonResponse(
        {
            "status": True,
            "message": "Password berhasil diubah.",
            "token": new_token.key,
        },
        status=200,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def api_rentals(request):
    """Mengambil riwayat penyewaan milik buyer yang sedang login."""
    profile, _ = Profile.objects.get_or_create(user=request.user)
    if not profile.is_buyer:
        return JsonResponse(
            {"status": False, "message": "Hanya akun Buyer yang dapat mengakses riwayat penyewaan."},
            status=403,
        )

    rentals_qs = request.user.rentals.all().order_by("-created_at")
    rentals_data = []
    for rental in rentals_qs:
        item = model_to_dict(rental)
        if hasattr(rental, "created_at"):
            item["created_at"] = rental.created_at
        for rel_name in ("product", "outfit", "item"):
            if hasattr(rental, rel_name):
                rel_obj = getattr(rental, rel_name)
                if rel_obj is not None:
                    item[f"{rel_name}_detail"] = {
                        "id": rel_obj.pk,
                        "name": getattr(rel_obj, "name", getattr(rel_obj, "title", str(rel_obj))),
                        "image": _serialize_value(getattr(rel_obj, "image", None)),
                    }
        rentals_data.append(_serialize_value(item))

    return JsonResponse(
        {
            "status": True,
            "count": len(rentals_data),
            "rentals": rentals_data,
        },
        status=200,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def api_shop_report(request):
    """Mengambil laporan toko milik seller yang sedang login."""
    profile, _ = Profile.objects.get_or_create(user=request.user)
    if not profile.is_seller:
        return JsonResponse(
            {"status": False, "message": "Hanya akun Seller yang dapat mengakses laporan toko."},
            status=403,
        )

    raw_report = get_seller_report(request.user)
    serialized_report = _serialize_value(raw_report)

    return JsonResponse(
        {
            "status": True,
            "shop_name": profile.shop_name,
            "report": serialized_report,
        },
        status=200,
    )
