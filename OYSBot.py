import requests
import os
from canvasapi import Canvas
from datetime import datetime, timedelta, timezone

# --- ORTAM DEĞİŞKENLERİNDEN ALACAK ---
API_URL = "https://estu.instructure.com"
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
    requests.post(url, data={"chat_id": CHAT_ID, "text": msg, "parse_mode": "HTML"})

def format_date(date_string):
    """Tarihi okunaklı hale getirir"""
    if not date_string: return ""
    try:
        dt = datetime.strptime(date_string, "%Y-%m-%dT%H:%M:%SZ")
        # UTC'den TR saatine (+3 saat) çevirim
        return (dt + timedelta(hours=3)).strftime("%d.%m.%Y %H:%M")
    except:
        return date_string

def check_new_items():
    # Şu anki zaman (UTC)
    now = datetime.now(timezone.utc)
    
    # Gecikmeleri önlemek için süreyi 35 dakikadan 45 dakikaya çıkardık
    time_threshold = now - timedelta(minutes=45) 
    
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
                    print(f"   -> Duyuru: {a.title}")
        except: pass

        # -------------------------------------------------------
        # 2. NOTLAR / SINAVLAR
        # -------------------------------------------------------
        try:
            submissions = course.get_multiple_submissions(student_ids=['self'], include=['assignment'])
            for sub in submissions:
                if not hasattr(sub, 'graded_at') or not sub.graded_at: continue
                graded_at = datetime.strptime(sub.graded_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

                if graded_at > time_threshold:
                    score = getattr(sub, 'grade', 'Görünmüyor')
                    assignment_name = sub.assignment['name'] if hasattr(sub, 'assignment') else "Bilinmeyen Ödev"
                    msg = (f"🎯 <b>NOT AÇIKLANDI!</b>\n\n"
                           f"📚 <b>Ders:</b> {course.name}\n"
                           f"📝 <b>Sınav:</b> {assignment_name}\n"
                           f"💯 <b>Notun:</b> {score}\n"
                           f"⏰ <b>Tarih:</b> {format_date(sub.graded_at)}")
                    send_telegram(msg)
                    print(f"   -> Not: {assignment_name}")
        except: pass

        # -------------------------------------------------------
        # 3. YENİ DOSYALAR (SLAYT / PDF)
        # -------------------------------------------------------
        try:
            files = course.get_files(sort='created_at', order='desc', per_page=10)
            for f in files:
                if not hasattr(f, 'created_at'): continue
                created_at = datetime.strptime(f.created_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                
                if created_at > time_threshold:
                    size_mb = round(f.size / (1024 * 1024), 2)
                    msg = (f"📂 <b>YENİ DERS MATERYALİ!</b>\n\n"
                           f"📚 <b>Ders:</b> {course.name}\n"
                           f"📄 <b>Dosya:</b> {f.display_name}\n"
                           f"💾 <b>Boyut:</b> {size_mb} MB\n"
                           f"🔗 <a href='{f.url}'>İndirmek İçin Tıkla</a>")
                    send_telegram(msg)
                    print(f"   -> Dosya: {f.display_name}")
        except: pass

        # -------------------------------------------------------
        # 4. TAKVİM VE ETKİNLİKLER (YENİ EKLENEN KISIM)
        # -------------------------------------------------------
        try:
            # Sadece önümüzdeki 2 haftanın etkinliklerine bakıyoruz
            events = course.get_calendar_events(
                start_date=datetime.now().strftime("%Y-%m-%d"),
                end_date=(datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d")
            )
            for e in events:
                # Eğer etkinlik son 45 dakika içinde oluşturulduysa veya güncellendiyse
                created_at = datetime.strptime(e.created_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                
                # Bazen 'updated_at' daha doğru sonuç verir, ikisini de kontrol edelim
                updated_at = created_at
                if hasattr(e, 'updated_at'):
                     updated_at = datetime.strptime(e.updated_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

                if created_at > time_threshold or updated_at > time_threshold:
                    msg = (f"🗓 <b>YENİ TAKVİM OLAYI!</b>\n\n"
                           f"📚 <b>Ders:</b> {course.name}\n"
                           f"📌 <b>Başlık:</b> {e.title}\n"
                           f"⏰ <b>Zaman:</b> {format_date(e.start_at)}\n"
                           f"🔗 <a href='{e.html_url}'>Detaylar</a>")
                    send_telegram(msg)
                    print(f"   -> Takvim: {e.title}")
        except: pass

if __name__ == "__main__":
    check_new_items()
