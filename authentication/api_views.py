import json
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout, update_session_auth_hash
from django.contrib.auth.models import User
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from datetime import date,datetime
from decimal import Decimal
from django.forms.models import model_to_dict
from cart.reports import get_seller_report
from .models import Profile
from .serializers import ProfileSerializer


def _parse_request_data(request):
    """Mendukung payload JSON (application/json) maupun form-data dari pbp_django_auth."""
    if request.content_type and "application/json" in request.content_type:
        try:
            return json.loads(request.body)
        except json.JSONDecodeError:
            return {}
    return request.POST

def _serialize_value(val):
    """Mengonversi tipe data Python/Django (Decimal, date, Model) agar aman di-JSON-kan."""
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if hasattr(val, "url"):  # ImageField / FileField
        return val.url if val else None
    if hasattr(val, "pk"):  # ForeignKey object
        return {
            "id": val.pk,
            "name": getattr(val, "name", getattr(val, "title", str(val))),
        }
    if isinstance(val, dict):
        return {k: _serialize_value(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_serialize_value(v) for v in val]
    return val

@csrf_exempt
@api_view(["POST"])
@permission_classes([AllowAny])
def api_login(request):
    data = _parse_request_data(request)
    username = data.get("username")
    password = data.get("password")

    user = authenticate(username=username, password=password)
    if user is not None:
        if user.is_active:
            auth_login(request, user)
            profile, _ = Profile.objects.get_or_create(user=user)
            return JsonResponse(
                {
                    "status": True,
                    "message": "Login berhasil!",
                    "username": user.username,
                    "role": profile.role,
                    "profile": ProfileSerializer(profile).data,
                },
                status=200,
            )
        return JsonResponse(
            {"status": False, "message": "Login gagal, akun dinonaktifkan."},
            status=401,
        )

    return JsonResponse(
        {"status": False, "message": "Login gagal, periksa kembali username atau kata sandi."},
        status=401,
    )


@csrf_exempt
@api_view(["POST"])
@permission_classes([AllowAny])
def api_signup(request):
    data = _parse_request_data(request)
    username = data.get("username", "").strip()
    email = data.get("email", "").strip()
    first_name = data.get("first_name", "").strip()
    password = data.get("password")
    password_confirm = data.get("password_confirm", password)
    role = data.get("role", Profile.Role.BUYER)
    shop_name = data.get("shop_name", "").strip()
    shop_description = data.get("shop_description", "").strip()

    if not username or not password:
        return JsonResponse(
            {"status": False, "message": "Username dan password wajib diisi."},
            status=400,
        )

    if password != password_confirm:
        return JsonResponse(
            {"status": False, "message": "Konfirmasi password tidak cocok."},
            status=400,
        )

    if role not in [Profile.Role.BUYER, Profile.Role.SELLER]:
        return JsonResponse(
            {"status": False, "message": "Role harus 'buyer' atau 'seller'."},
            status=400,
        )

    if role == Profile.Role.SELLER and not shop_name:
        return JsonResponse(
            {"status": False, "message": "Nama toko wajib diisi untuk akun Seller."},
            status=400,
        )

    if User.objects.filter(username=username).exists():
        return JsonResponse(
            {"status": False, "message": "Username sudah digunakan."},
            status=400,
        )

    # Membuat User akan otomatis memicu signal post_save -> create_profile
    user = User.objects.create_user(
        username=username,
        email=email,
        first_name=first_name,
        password=password,
    )

    profile = user.profile
    profile.role = role
    if role == Profile.Role.SELLER:
        profile.shop_name = shop_name
        profile.shop_description = shop_description
    profile.save()

    return JsonResponse(
        {
            "status": True,
            "message": "Akun berhasil dibuat!",
            "username": user.username,
            "role": profile.role,
            "profile": ProfileSerializer(profile).data,
        },
        status=201,
    )


@csrf_exempt
@api_view(["POST"])
def api_logout(request):
    username = request.user.username if request.user.is_authenticated else ""
    try:
        auth_logout(request)
        return JsonResponse(
            {
                "username": username,
                "status": True,
                "message": "Logout berhasil!",
            },
            status=200,
        )
    except Exception:
        return JsonResponse(
            {"status": False, "message": "Logout gagal."},
            status=401,
        )


@csrf_exempt
@api_view(["GET", "POST", "PATCH"])
@permission_classes([IsAuthenticated])
def api_profile(request):
    """
    GET: Ambil data profil & preferensi ukuran user yang sedang login.
    POST / PATCH: Update profil, ukuran pakaian (clothing_size, height_cm, chest_cm, waist_cm),
                  favorite_styles, atau info toko seller.
    """
    profile, _ = Profile.objects.get_or_create(user=request.user)

    if request.method == "GET":
        serializer = ProfileSerializer(profile)
        return JsonResponse({"status": True, "profile": serializer.data}, status=200)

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
        {"status": False, "message": "Validasi gagal.", "errors": serializer.errors},
        status=400,
    )


@csrf_exempt
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def api_change_password(request):
    data = _parse_request_data(request)
    old_password = data.get("old_password")
    new_password = data.get("new_password")
    confirm_password = data.get("confirm_password", new_password)

    if not request.user.check_password(old_password):
        return JsonResponse(
            {"status": False, "message": "Password lama salah."},
            status=400,
        )

    if not new_password or new_password != confirm_password:
        return JsonResponse(
            {"status": False, "message": "Password baru tidak valid atau tidak cocok."},
            status=400,
        )

    request.user.set_password(new_password)
    request.user.save()
    update_session_auth_hash(request, request.user)
    return JsonResponse({"status": True, "message": "Password berhasil diubah!"}, status=200)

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
        # Sertakan field auto_now_add seperti created_at jika tidak masuk model_to_dict
        if hasattr(rental, "created_at"):
            item["created_at"] = rental.created_at
        # Sertakan detail produk terkait jika ada relasi ke outfit/product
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