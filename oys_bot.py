import time
import os
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import requests
from canvasapi import Canvas

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# --- GENEL AYARLAR ---

API_URL = os.environ.get("CANVAS_API_URL", "https://estuoys.eskisehir.edu.tr")
API_KEY = os.environ.get("CANVAS_API_KEY")

TELEGRAM_TOKEN = os.environ.get("OYS_TELEGRAM_TOKEN") or os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("OYS_CHAT_ID") or os.environ.get("TELEGRAM_CHAT_ID")

# SQLite veritabanı (betikle aynı klasörde sabit olsun)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "oys_bot.db")


# --- GÜVENLİK / BAŞLANGIÇ KONTROLLERİ ---

if not API_KEY or API_KEY.startswith("BURAYA"):
    print("HATA: Canvas API anahtarını düzgün doldurmadın.")
    raise SystemExit(1)

if not TELEGRAM_TOKEN or not CHAT_ID:
    print("HATA: Telegram ayarları eksik.")
    raise SystemExit(1)


# --- CANVAS ve DB BAĞLANTISI ---

canvas = Canvas(API_URL, API_KEY)
user = canvas.get_current_user()


def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS items (
            unique_key TEXT PRIMARY KEY,
            item_type  TEXT NOT NULL,
            course_id  INTEGER,
            created_at TEXT NOT NULL,
            payload    TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def item_exists(unique_key: str) -> bool:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM items WHERE unique_key = ? LIMIT 1", (unique_key,))
    row = cur.fetchone()
    conn.close()
    return row is not None


def insert_item(unique_key: str, item_type: str, course_id: int | None, payload: dict) -> None:
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT OR IGNORE INTO items (unique_key, item_type, course_id, created_at, payload) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            unique_key,
            item_type,
            course_id,
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            json.dumps(payload, ensure_ascii=False),
        ),
    )
    conn.commit()
    conn.close()


# --- YARDIMCI FONKSİYONLAR ---

def send_telegram(msg: str) -> None:
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(
            url,
            data={"chat_id": CHAT_ID, "text": msg, "parse_mode": "HTML"},
            timeout=10,
        )
    except Exception as e:
        print(f"Telegram hatası: {e}")


def format_date(date_string: str | None) -> str:
    if not date_string:
        return ""
    try:
        dt = datetime.strptime(date_string, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        dt_local = dt + timedelta(hours=3)  # UTC+3
        return dt_local.strftime("%d.%m.%Y %H:%M")
    except Exception:
        return date_string


def get_active_courses():
    try:
        return list(user.get_courses(enrollment_state="active"))
    except Exception as e:
        print(f"❌ Derslere erişilemedi: {e}")
        return []


# --- TİP BAZLI ÇEKME ve KAYDETME ---

def fetch_announcements(initial_scan: bool = False):
    courses = get_active_courses()
    for course in courses:
        try:
            # Bazı Canvas kurulumlarında global get_announcements kısıtlı olabiliyor.
            # Bu yüzden kurs bazlı "duyuru" tartışmalarını çekiyoruz.
            anns = course.get_discussion_topics(only_announcements=True)
            for a in anns:
                unique_id = f"ann_{a.id}"
                if item_exists(unique_id):
                    continue

                payload = {
                    "course_id": course.id,
                    "course_name": course.name,
                    "id": a.id,
                    "title": a.title,
                    "url": getattr(a, "html_url", getattr(a, "url", None)),
                }
                insert_item(unique_id, "announcement", course.id, payload)

                # İlk kurulum taramasında sadece veritabanına yaz, mesaj atma
                if initial_scan:
                    continue

                # İlk kez görülen duyuruyu bir kere gönder
                url = getattr(a, "html_url", getattr(a, "url", None))
                msg = (
                    f"📢 <b>YENİ DUYURU!</b>\n\n"
                    f"📚 <b>Ders:</b> {course.name}\n"
                    f"📝 <b>Başlık:</b> {a.title}\n"
                    f"🔗 <a href='{url}'>Oku</a>"
                )
                send_telegram(msg)
        except Exception as e:
            print(f"Duyuru hatası ({course.id}): {e}")


def fetch_grades(initial_scan: bool = False):
    courses = get_active_courses()
    for course in courses:
        try:
            submissions = course.get_multiple_submissions(
                student_ids=["self"],
                include=["assignment"],
            )
            for sub in submissions:
                if not getattr(sub, "graded_at", None):
                    continue

                grade = getattr(sub, "grade", None)
                unique_id = f"grade_{sub.id}_{grade}"
                if item_exists(unique_id):
                    continue

                ass_name = sub.assignment.get("name") if hasattr(sub, "assignment") else "Ödev"
                payload = {
                    "course_id": course.id,
                    "course_name": course.name,
                    "submission_id": sub.id,
                    "assignment_name": ass_name,
                    "grade": grade,
                    "graded_at": getattr(sub, "graded_at", None),
                }
                insert_item(unique_id, "grade", course.id, payload)

                if initial_scan:
                    continue

                score = grade or "Görünmüyor"
                msg = (
                    f"🎯 <b>NOT AÇIKLANDI!</b>\n\n"
                    f"📚 <b>Ders:</b> {course.name}\n"
                    f"📝 <b>Sınav:</b> {ass_name}\n"
                    f"💯 <b>Notun:</b> {score}"
                )
                send_telegram(msg)
        except Exception as e:
            print(f"Not hatası ({course.id}): {e}")


def fetch_assignments(initial_scan: bool = False):
    """Derslerin ödev listesini çeker, yeni ödevler için bildirim gönderir."""
    courses = get_active_courses()
    for course in courses:
        try:
            assignments = course.get_assignments()
            for a in assignments:
                unique_id = f"ass_{a.id}"
                if item_exists(unique_id):
                    continue

                payload = {
                    "course_id": course.id,
                    "course_name": course.name,
                    "id": a.id,
                    "name": a.name,
                    "description": getattr(a, "description", None),
                    "due_at": getattr(a, "due_at", None),
                    "html_url": getattr(a, "html_url", None),
                }
                insert_item(unique_id, "assignment", course.id, payload)

                if initial_scan:
                    continue

                due_str = format_date(getattr(a, "due_at", None))
                link_html = ""
                if hasattr(a, "html_url") and a.html_url:
                    link_html = f"🔗 <a href='{a.html_url}'>Git</a>\n"

                msg_lines = [
                    "📝 <b>YENİ ÖDEV AÇILDI!</b>",
                    "",
                    f"📚 <b>Ders:</b> {course.name}",
                    f"📌 <b>Başlık:</b> {a.name}",
                ]
                if due_str:
                    msg_lines.append(f"⏰ <b>Son Tarih:</b> {due_str}")
                if link_html:
                    msg_lines.append(link_html.strip())

                send_telegram("\n".join(msg_lines))
        except Exception as e:
            print(f"Ödev hatası ({course.id}): {e}")


def fetch_files(initial_scan: bool = False):
    courses = get_active_courses()
    for course in courses:
        try:
            files = course.get_files(sort="created_at", order="desc", per_page=10)
            for f in files:
                unique_id = f"file_{f.id}"
                if item_exists(unique_id):
                    continue

                payload = {
                    "course_id": course.id,
                    "course_name": course.name,
                    "id": f.id,
                    "display_name": f.display_name,
                    "url": f.url,
                    "created_at": getattr(f, "created_at", None),
                }
                insert_item(unique_id, "file", course.id, payload)

                if initial_scan:
                    continue

                msg = (
                    f"📂 <b>YENİ DOSYA!</b>\n\n"
                    f"📚 <b>Ders:</b> {course.name}\n"
                    f"📄 <b>Dosya:</b> {f.display_name}\n"
                    f"🔗 <a href='{f.url}'>İndir</a>"
                )
                send_telegram(msg)
        except Exception as e:
            # Bazı derslerde dosya görme yetkisi olmayabilir; bu durumda sessizce geç.
            msg = str(e)
            if "not authorized" in msg or "yetkisi yok" in msg:
                continue
            print(f"Dosya hatası ({course.id}): {e}")


def fetch_calendar_assignments(initial_scan: bool = False):
    # Takvimde önümüzdeki 21 gün içindeki ödevler
    now = datetime.now(timezone.utc)
    end_date = now + timedelta(days=21)
    start_str = now.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")

    try:
        cal_assignments = list(
            canvas.get_calendar_events(
                start_date=start_str,
                end_date=end_str,
                type="assignment",
            )
        )
    except Exception as e:
        print(f"Takvim ödevleri çekilemedi: {e}")
        return

    # Ders isimlerini hızlı bulmak için küçük bir cache
    course_cache: dict[int, str] = {}

    def get_course_name_by_id(cid: int) -> str:
        if cid in course_cache:
            return course_cache[cid]
        for c in get_active_courses():
            course_cache[c.id] = c.name
        return course_cache.get(cid, "Bilinmeyen Ders")

    for item in cal_assignments:
        unique_id = f"cal_ass_{item.id}"
        if item_exists(unique_id):
            continue

        date_val = getattr(item, "start_at", getattr(item, "end_at", None))
        if not date_val:
            continue

        # Sadece gelecektekileri gönder
        try:
            dt = datetime.strptime(date_val, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if dt < now:
                continue
        except Exception:
            pass

        title = getattr(item, "title", "İsimsiz Ödev")
        course_id = None
        course_name = "Bilinmeyen Ders"
        try:
            ctx = getattr(item, "context_code", "")
            if ctx.startswith("course_"):
                course_id = int(ctx.split("_")[1])
                course_name = get_course_name_by_id(course_id)
        except Exception:
            pass

        payload = {
            "course_id": course_id,
            "course_name": course_name,
            "id": item.id,
            "title": title,
            "date_raw": date_val,
            "date": format_date(date_val),
            "html_url": getattr(item, "html_url", None),
        }
        insert_item(unique_id, "calendar_assignment", course_id or 0, payload)

        if initial_scan:
            continue

        link_html = ""
        if hasattr(item, "html_url"):
            link_html = f"🔗 <a href='{item.html_url}'>Git</a>\n"

        msg = (
            f"📝 <b>TAKVİME YENİ ÖDEV EKLENDİ!</b>\n\n"
            f"📚 <b>Ders:</b> {course_name}\n"
            f"📌 <b>Başlık:</b> {title}\n"
            f"⏰ <b>Tarih:</b> {format_date(date_val)}\n"
            f"{link_html}".strip()
        )
        send_telegram(msg)


# --- RUTİN TARAYICI ---

def run_scan(initial_scan: bool = False):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] 🔎 Tarama başlıyor (initial={initial_scan})...")
    
    try:
        fetch_announcements(initial_scan=initial_scan)
        fetch_grades(initial_scan=initial_scan)
        fetch_assignments(initial_scan=initial_scan)
        fetch_files(initial_scan=initial_scan)
        fetch_calendar_assignments(initial_scan=initial_scan)
        print(f"[{ts}] ✅ Tarama bitti.")
    except Exception as e:
        error_msg = f"[{ts}] ❌ Tarama sırasında hata: {e}"
        print(error_msg)
        import traceback
        traceback.print_exc()
        # Kritik hataları Telegram'a bildir (initial_scan dışında)
        if not initial_scan:
            send_telegram(f"⚠️ <b>Bot Hatası!</b>\n\n{error_msg}")


# --- DURUM ÖZETİ MESAJI ---

def send_status_summary():
    """Veritabanındaki mevcut kayıtların kısa bir özetini Telegram'a yollar."""
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT item_type, COUNT(*) FROM items GROUP BY item_type")
        rows = cur.fetchall()
        conn.close()
    except Exception as e:
        print(f"Durum özeti okunamadı: {e}")
        return

    if not rows:
        return

    lines = ["🤖 <b>OYS Bot aktif!</b>", "", "Şu ana kadar kaydedilenler:"]
    type_labels = {
        "announcement": "Duyuru",
        "grade": "Not",
        "assignment": "Ödev",
        "file": "Dosya",
        "calendar_assignment": "Takvim Ödevi",
    }

    for item_type, count in rows:
        label = type_labels.get(item_type, item_type)
        lines.append(f"• <b>{label}:</b> {count}")

    lines.append("")
    lines.append("Bundan sonra sadece <b>yeni</b> duyuru/not/dosya/ödevler için bildirim göndereceğim.")

    send_telegram("\n".join(lines))


# --- ANA ÇALIŞMA DÖNGÜSÜ ---

def main(continuous_mode: bool = True):
    """
    Ana fonksiyon.
    
    Args:
        continuous_mode: True ise sürekli çalışır (5 dakikada bir), 
                        False ise tek seferlik tarama yapar (scheduled task için)
    """
    print("🚀 OYS Bot (v2) başlatılıyor...")
    init_db()

    # Veritabanı tamamen boşsa ilk taramayı "sessiz" yap (sadece kaydet, Telegram atma)
    db_is_empty = False
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM items")
        count = cur.fetchone()[0]
        db_is_empty = count == 0
        conn.close()
    except Exception:
        db_is_empty = True

    if db_is_empty:
        print("⚙️ İlk kurulum taraması (sessiz mod)...")
        run_scan(initial_scan=True)
        # Kullanıcı emin olabilsin diye bir kerelik durum özeti gönder
        send_status_summary()

    # Tek seferlik mod: sadece bir tarama yap ve çık
    if not continuous_mode:
        print("🔄 Tek seferlik tarama modu...")
        run_scan(initial_scan=False)
        print("✅ Tarama tamamlandı, çıkılıyor.")
        return

    # Sürekli çalışma modu
    print("✅ Bot nöbet moduna geçti. (Her 5 dakikada bir kontrol)")
    consecutive_errors = 0
    max_consecutive_errors = 5
    
    while True:
        try:
            run_scan(initial_scan=False)
            consecutive_errors = 0  # Başarılı tarama sonrası hata sayacını sıfırla
            time.sleep(300)  # 5 dakika bekle
        except KeyboardInterrupt:
            print("\n⚠️ Bot durduruldu (Ctrl+C)")
            send_telegram("🛑 <b>Bot durduruldu!</b>\n\nManuel olarak kapatıldı.")
            break
        except Exception as e:
            consecutive_errors += 1
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            error_msg = f"[{ts}] ❌ Ana döngü hatası: {e}"
            print(error_msg)
            import traceback
            traceback.print_exc()
            
            # Çok fazla ardışık hata olursa bildir
            if consecutive_errors >= max_consecutive_errors:
                send_telegram(
                    f"🚨 <b>Kritik Hata!</b>\n\n"
                    f"Bot {consecutive_errors} kez üst üste hata verdi.\n"
                    f"Son hata: {error_msg}\n\n"
                    f"Bot durduruluyor. Lütfen logları kontrol edin."
                )
                break
            
            # Hatalardan sonra biraz bekle (daha kısa süre)
            print(f"⚠️ {consecutive_errors}. hata. 60 saniye bekleniyor...")
            time.sleep(60)  # Hata durumunda 1 dakika bekle


if __name__ == "__main__":
    import sys
    # Eğer '--once' argümanı verilirse tek seferlik mod
    continuous = "--once" not in sys.argv
    main(continuous_mode=continuous)
