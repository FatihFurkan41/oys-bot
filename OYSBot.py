import requests
import os
from canvasapi import Canvas
from datetime import datetime, timedelta, timezone

# --- ORTAM DEĞİŞKENLERİNDEN ALACAK ---
# GitHub'ın "Secrets" kısmına kaydedeceğiz, koda yazmayacağız.
API_URL = "https://estuoys.eskisehir.edu.tr"
API_KEY = os.environ.get("CANVAS_KEY")
TELEGRAM_TOKEN = os.environ.get("TG_TOKEN")
CHAT_ID = os.environ.get("TG_CHAT_ID")

if not API_KEY or not TELEGRAM_TOKEN:
    print("HATA: Tokenlar bulunamadı!")
    exit(1)

canvas = Canvas(API_URL, API_KEY)
user = canvas.get_current_user()

def send_telegram(msg):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": CHAT_ID, "text": msg})

def check_new_items():
    # Şu anki zaman (UTC) ve 35 dakika öncesi
    now = datetime.now(timezone.utc)
    time_threshold = now - timedelta(minutes=35)

    print(f"🔎 Tarama Başladı... ({time_threshold.strftime('%H:%M')} sonrasına bakılıyor)")

    try:
        courses = list(user.get_courses(enrollment_state='active'))
    except:
        print("❌ Derslere erişilemedi.")
        return

    for course in courses:
        # 1. DUYURULAR
        try:
            # Son 14 günün duyurularını çek (Canvas API bazen tarih filtresinde sapıtabiliyor)
            anns = canvas.get_announcements(context_codes=[f"course_{course.id}"], start_date="2025-01-01")

            for a in anns:
                # Duyuru tarihini UTC objesine çevir
                posted_at = datetime.strptime(a.posted_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

                # EĞER duyuru son 35 dakika içinde atılmışsa -> BİLDİR
                if posted_at > time_threshold:
                    msg = f"📢 YENİ DUYURU!\n\n📚 {course.name}\n📝 {a.title}\n🔗 {a.url}"
                    send_telegram(msg)
                    print(f"   -> Gönderildi: {a.title}")
        except: pass

        # 2. ÖDEVLER
        try:
            assigns = course.get_assignments(bucket='upcoming')
            for a in assigns:
                # Ödevin oluşturulma veya güncellenme tarihine bakmıyoruz (Canvas bunu karıştırabilir).
                # GitHub Actions mantığında ödev takibi biraz zordur çünkü ödev 1 ay önceden eklenmiş olabilir.
                # Bu yüzden SADECE DUYURULARI takip etmek bu yöntem için en sağlıklısıdır.
                # Yine de "yeni açıklanan" ödev mantığı karmaşık olduğu için burayı pas geçiyorum.
                pass
        except: pass

if __name__ == "__main__":
    check_new_items()