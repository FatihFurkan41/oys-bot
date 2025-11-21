import requests
import os
from canvasapi import Canvas
from datetime import datetime, timedelta, timezone

# --- ORTAM DEĞİŞKENLERİNDEN ALACAK ---
API_URL = "https://estuoys.eskisehir.edu.tr"
API_KEY = os.environ.get("CANVAS_KEY")
TELEGRAM_TOKEN = os.environ.get("TG_TOKEN")
CHAT_ID = os.environ.get("TG_CHAT_ID")

if not API_KEY or not TELEGRAM_TOKEN:
    print("HATA: Tokenlar bulunamadı! (Secrets ayarlarını kontrol et)")
    exit(1)

canvas = Canvas(API_URL, API_KEY)
user = canvas.get_current_user()

def send_telegram(msg):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    # Mesajın içindeki HTML etiketlerini (kalın yazı vs) kullanabilmek için parse_mode ekledik
    requests.post(url, data={"chat_id": CHAT_ID, "text": msg, "parse_mode": "HTML"})

def format_date(date_string):
    """Tarihi okunaklı hale getirir"""
    if not date_string: return ""
    try:
        dt = datetime.strptime(date_string, "%Y-%m-%dT%H:%M:%SZ")
        # UTC'den TR saatine (+3 saat) basitçe çevirim (Görsel amaçlı)
        return (dt + timedelta(hours=3)).strftime("%d.%m.%Y %H:%M")
    except:
        return date_string

def check_new_items():
    # Şu anki zaman (UTC) ve 35 dakika öncesi (GitHub Actions genelde UTC çalışır)
    now = datetime.now(timezone.utc)
    time_threshold = now - timedelta(minutes=35) 
    
    print(f"🔎 Tarama Başladı... ({time_threshold.strftime('%H:%M')} sonrası kontrol ediliyor)")

    try:
        courses = list(user.get_courses(enrollment_state='active'))
    except Exception as e:
        print(f"❌ Derslere erişilemedi: {e}")
        return

    for course in courses:
        # -------------------------------------------------------
        # 1. DUYURULAR
        # -------------------------------------------------------
        try:
            # Son 14 günün duyurularını çek
            anns = canvas.get_announcements(context_codes=[f"course_{course.id}"], start_date="2025-01-01")
            
            for a in anns:
                if not a.posted_at: continue
                
                posted_at = datetime.strptime(a.posted_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                
                if posted_at > time_threshold:
                    msg = (f"📢 <b>YENİ DUYURU!</b>\n\n"
                           f"📚 <b>Ders:</b> {course.name}\n"
                           f"📝 <b>Başlık:</b> {a.title}\n"
                           f"🔗 <a href='{a.url}'>Duyuruya Git</a>")
                    send_telegram(msg)
                    print(f"   -> Duyuru gönderildi: {a.title}")
        except: pass

        # -------------------------------------------------------
        # 2. NOTLAR / SINAVLAR (YENİ EKLENEN KISIM)
        # -------------------------------------------------------
        try:
            # include=['assignment'] parametresi sayesinde notun hangi ödeve ait olduğunu da çekiyoruz
            submissions = course.get_multiple_submissions(student_ids=['self'], include=['assignment'])
            
            for sub in submissions:
                # Eğer henüz not girilmediyse (graded_at yoksa) geç
                if not hasattr(sub, 'graded_at') or not sub.graded_at:
                    continue

                # Not girilme tarihini kontrol et
                graded_at = datetime.strptime(sub.graded_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

                if graded_at > time_threshold:
                    # Notu al (Bazen puan, bazen harf olabilir)
                    score = getattr(sub, 'grade', 'Görünmüyor')
                    assignment_name = sub.assignment['name'] if hasattr(sub, 'assignment') else "Bilinmeyen Ödev"
                    
                    msg = (f"🎯 <b>NOT AÇIKLANDI!</b>\n\n"
                           f"📚 <b>Ders:</b> {course.name}\n"
                           f"📝 <b>Sınav/Ödev:</b> {assignment_name}\n"
                           f"💯 <b>Notun:</b> {score}\n"
                           f"⏰ <b>Açıklanma:</b> {format_date(sub.graded_at)}")
                    
                    send_telegram(msg)
                    print(f"   -> Not gönderildi: {assignment_name} = {score}")

        except Exception as e:
            # print(f"Hata ({course.name}): {e}") # Hata ayıklama için açılabilir
            pass

if __name__ == "__main__":
    check_new_items()
