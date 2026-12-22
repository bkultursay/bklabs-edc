"""Giriş / kayıt / şifre sıfırlama sayfaları için TR-EN metinleri."""
from typing import Optional

SUPPORTED = ("tr", "en")
DEFAULT_LANG = "tr"

TEXT = {
    "tr": {
        "html_lang": "tr",
        "tagline": "research without boundaries",
        "product_line": "Çok merkezli klinik araştırmalar için veri girişi ve analiz platformu.",
        "manifesto_1": "Bilimsel ilerleme; kurumsal ayrıcalığa, pahalı araçlara ya da merkezi sistemlere bağlı olmamalıdır.",
        "manifesto_2": "erişilebilir, açık ve bağımsız araçlar geliştirerek dünyanın her yerindeki araştırmacıları güçlendirir.",
        "footer": "© 2026 BKLabs",
        "illustration_alt": "Dağınık gözlemlerin prizmadan geçip düzenli araştırma verisine dönüşmesi",
        "lang_switch_label": "Dil",
        "demo_banner": "Test ortamı: gerçek hasta verisi girmeyin. Girilen veriler silinebilir.",
        "demo_try": "Demoyu dene",
        "demo_try_note": "Hesap gerekmez. Size ait geçici bir örnek çalışma açılır.",
        # giriş
        "title_login": "BKLabs | Giriş",
        "login_title": "BKLabs'a giriş yapın",
        "login_sub": "Araştırmacı erişimi",
        "username": "Kullanıcı adı",
        "password": "Şifre",
        "show_password": "Şifreyi göster",
        "hide_password": "Şifreyi gizle",
        "login_btn": "Giriş yap",
        "invite_only_title": "Yalnızca davetle erişilir.",
        "invite_only_body": "Hesabınız yoksa proje koordinatörünüzden davet bağlantısı isteyin.",
        "forgot_title": "Şifrenizi mi unuttunuz?",
        "forgot_body": "Koordinatörünüzden tek kullanımlık şifre sıfırlama bağlantısı isteyin.",
        # kayıt
        "title_register": "BKLabs | Hesap oluştur",
        "register_title": "Hesabınızı oluşturun",
        "register_invite_line": "Davet: {project} · {site}",
        "full_name": "Ad soyad",
        "email": "E-posta",
        "phone": "Cep telefonu (isteğe bağlı)",
        "password_hint": "En az {n} karakter.",
        "password_confirm": "Şifre (tekrar)",
        "ack_no_identifiers": "Sisteme hasta adı, TC kimlik numarası gibi kimlik bilgileri girmeyeceğimi onaylıyorum.",
        "register_btn": "Hesap oluştur",
        "back_to_login": "Giriş sayfasına dön",
        # şifre sıfırlama
        "title_reset": "BKLabs | Yeni şifre",
        "reset_title": "Yeni şifre belirleyin",
        "reset_account_line": "Hesap: {username}",
        "new_password": "Yeni şifre",
        "reset_btn": "Şifreyi kaydet",
        # mesajlar
        "err_bad_login": "Kullanıcı adı veya şifre hatalı.",
        "err_inactive": "Hesabınız pasif durumda. Koordinatörünüzle iletişime geçin.",
        "err_rate_limited": "Çok fazla başarısız deneme. Lütfen yaklaşık {minutes} dakika sonra tekrar deneyin.",
        "err_invite_required": "Bu platform yalnızca davet ile erişilebilir. Geçerli bir davet bağlantısı gereklidir.",
        "err_invite_invalid": "Davet bağlantısı geçersiz, daha önce kullanılmış veya süresi dolmuş.",
        "err_user_exists": "Bu kullanıcı adı veya e-posta zaten kayıtlı.",
        "err_pw_short": "Şifre en az {n} karakter olmalıdır.",
        "err_pw_mismatch": "Şifreler birbiriyle uyuşmuyor.",
        "err_username_invalid": "Kullanıcı adı 3-32 karakter olmalı; yalnızca harf, rakam, nokta, tire ve alt çizgi içerebilir.",
        "err_email_invalid": "Geçerli bir e-posta adresi girin.",
        "err_name_required": "Ad soyad boş olamaz.",
        "err_ack_required": "Devam etmek için kimlik bilgisi girmeyeceğinizi onaylamalısınız.",
        "err_reset_invalid": "Şifre sıfırlama bağlantısı geçersiz, kullanılmış veya süresi dolmuş. Koordinatörünüzden yenisini isteyin.",
        "success_registered": "Hesabınız oluşturuldu. Kullanıcı adı ve şifrenizle giriş yapabilirsiniz.",
        "success_reset": "Şifreniz güncellendi. Yeni şifrenizle giriş yapabilirsiniz.",
    },
    "en": {
        "html_lang": "en",
        "tagline": "research without boundaries",
        "product_line": "Data capture and analysis platform for multi-center clinical research.",
        "manifesto_1": "Scientific progress should not depend on institutional privilege, expensive tools, or centralized systems.",
        "manifesto_2": "builds accessible, open, and independent tools that empower researchers everywhere.",
        "footer": "© 2026 BKLabs",
        "illustration_alt": "A prism transforming scattered observations into structured research data",
        "lang_switch_label": "Language",
        "demo_banner": "Test environment: do not enter real patient data. Entered data may be deleted.",
        "demo_try": "Try the demo",
        "demo_try_note": "No account needed. Opens your own temporary sample study (in Turkish).",
        "title_login": "BKLabs | Sign in",
        "login_title": "Sign in to BKLabs",
        "login_sub": "Researcher access",
        "username": "Username",
        "password": "Password",
        "show_password": "Show password",
        "hide_password": "Hide password",
        "login_btn": "Sign in",
        "invite_only_title": "Access by invitation only.",
        "invite_only_body": "If you do not have an account, ask your project coordinator for an invitation link.",
        "forgot_title": "Forgot your password?",
        "forgot_body": "Ask your coordinator for a one-time password reset link.",
        "title_register": "BKLabs | Create account",
        "register_title": "Create your account",
        "register_invite_line": "Invitation: {project} · {site}",
        "full_name": "Full name",
        "email": "Email",
        "phone": "Mobile phone (optional)",
        "password_hint": "At least {n} characters.",
        "password_confirm": "Password (repeat)",
        "ack_no_identifiers": "I confirm that I will not enter identifying information such as patient names or national ID numbers.",
        "register_btn": "Create account",
        "back_to_login": "Back to sign in",
        "title_reset": "BKLabs | New password",
        "reset_title": "Set a new password",
        "reset_account_line": "Account: {username}",
        "new_password": "New password",
        "reset_btn": "Save password",
        "err_bad_login": "Incorrect username or password.",
        "err_inactive": "Your account is inactive. Please contact your coordinator.",
        "err_rate_limited": "Too many failed attempts. Please try again in about {minutes} minutes.",
        "err_invite_required": "This platform is accessible by invitation only. A valid invitation link is required.",
        "err_invite_invalid": "The invitation link is invalid, already used or expired.",
        "err_user_exists": "This username or email is already registered.",
        "err_pw_short": "Password must be at least {n} characters.",
        "err_pw_mismatch": "Passwords do not match.",
        "err_username_invalid": "Username must be 3-32 characters and may contain only letters, digits, dots, hyphens and underscores.",
        "err_email_invalid": "Enter a valid email address.",
        "err_name_required": "Full name is required.",
        "err_ack_required": "You must confirm that you will not enter identifying information to continue.",
        "err_reset_invalid": "The password reset link is invalid, used or expired. Ask your coordinator for a new one.",
        "success_registered": "Your account has been created. You can now sign in.",
        "success_reset": "Your password has been updated. You can now sign in.",
    },
}


def normalize(lang: Optional[str]) -> Optional[str]:
    lang = (lang or "").strip().lower()[:2]
    return lang if lang in SUPPORTED else None


def texts(lang: str) -> dict:
    return TEXT.get(lang, TEXT[DEFAULT_LANG])


def msg(lang: str, key: str, **kwargs) -> str:
    text = texts(lang).get(key, key)
    return text.format(**kwargs) if kwargs else text
