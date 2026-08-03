"""
generate_events.py

Sahte oyuncu (player) event verisi ureten script.
Amac: Gercek bir mobile/online oyunun tracking sistemindeki tipik
"broken funnel" problemlerini simule etmek.

Funnel adimlari (sirasiyla):
    install -> tutorial_complete -> level_1_complete -> first_purchase -> day7_retention

Enjekte edilen bug'lar:
    1. MISSING_STEP     -> bazi oyuncularda tutorial_complete hic loglanmiyor
    2. DUPLICATE_EVENT   -> ayni event, ayni user icin birden fazla kez (farkli timestamp)
    3. OUT_OF_ORDER      -> bir event'in timestamp'i, ondan once gelmesi gereken
                            event'ten daha erken gorunuyor (saat senkron hatasi)
    4. NULL_USER_ID      -> user_id bos, ama device_id var (login oncesi event)
    5. DUPLICATE_USER    -> guest kullanici sonradan login oluyor, ayni kisi
                            iki farkli user_id ile funnel'da goruniyor
    6. TIMEZONE_MIX      -> bazi event'ler UTC, bazilari local time damgali
       (timezone_offset_minutes kolonunda görülür, kasıtlı tutarsız birakildi)

Cikti: JSON Lines formatinda, gunluk partition'lara ayrilmis dosyalar.
    data/raw/events/dt=YYYY-MM-DD/events.jsonl
"""

import json
import os
import random
import uuid
from datetime import datetime, timedelta

from faker import Faker

fake = Faker()
random.seed(42)  # tekrarlanabilir sonuclar icin

# ---------------------------------------------------------------------------
# Ayarlar
# ---------------------------------------------------------------------------

NUM_PLAYERS = 5000
START_DATE = datetime(2026, 1, 1)
NUM_DAYS = 14  # kac gunluk veri uretilecek
OUTPUT_DIR = os.path.join(os.path.dirname(
    __file__), "..", "data", "raw", "events")

FUNNEL_STEPS = [
    "install",
    "tutorial_complete",
    "level_1_complete",
    "first_purchase",
    "day7_retention",
]

# Her adimdan bir sonrakine gecis olasiligi (gercek drop-off simule ediyor)
STEP_CONVERSION_RATE = {
    "install": 1.0,              # herkes install eder
    "tutorial_complete": 0.75,   # %75'i tutorial'i bitirir
    "level_1_complete": 0.65,    # tutorial'i bitirenlerin %65'i level 1'i biter
    "first_purchase": 0.20,      # level 1'i bitirenlerin %20'si satin alir
    "day7_retention": 0.35,      # satin alanlarin %35'i 7 gun sonra donuyor
}

# Bug enjeksiyon oranlari
BUG_RATES = {
    "missing_tutorial": 0.12,     # oyuncularin %12'sinde tutorial event'i kayboluyor
    "duplicate_event": 0.08,      # event'lerin %8'i duplicate atiliyor
    "out_of_order": 0.06,         # event'lerin %6'sinda timestamp mantigi bozuk
    # event'lerin %5'inde user_id null (device_id var)
    "null_user_id": 0.05,
    "duplicate_user_identity": 0.07,  # oyuncularin %7'si guest->login split yasiyor
    # event'lerin %15'i local time damgali (UTC degil)
    "timezone_mix": 0.15,
}

PLATFORMS = ["ios", "android", "web"]
COUNTRIES = ["TR", "US", "DE", "GB", "BR", "IN", "FR"]


def make_event(user_id, device_id, event_name, ts, platform, country,
               extra_fields=None, apply_timezone_bug=False):
    """Tek bir event objesi olusturur."""
    event = {
        "event_id": str(uuid.uuid4()),
        "user_id": user_id,
        "device_id": device_id,
        "event_name": event_name,
        "platform": platform,
        "country": country,
    }

    if apply_timezone_bug:
        # Bug: bazi event'ler UTC yerine yerel saatle damgalanmis,
        # offset bilgisi ayri bir kolonda tutuluyor (gercek hayattaki
        # "SDK bazi cihazlarda local time gonderiyordu" hatasi)
        offset_minutes = random.choice(
            [-300, -180, 60, 180, 330])  # farkli timezone'lar
        local_ts = ts + timedelta(minutes=offset_minutes)
        event["event_timestamp"] = local_ts.isoformat()
        event["timezone_offset_minutes"] = offset_minutes
        event["is_utc"] = False
    else:
        event["event_timestamp"] = ts.isoformat()
        event["timezone_offset_minutes"] = 0
        event["is_utc"] = True

    if extra_fields:
        event.update(extra_fields)

    return event


def generate_player_events(player_index: int, install_date: datetime):
    """Bir oyuncu icin tum funnel event'lerini (bug'lar dahil) uretir."""
    events = []

    device_id = f"dev_{uuid.uuid4().hex[:12]}"
    user_id = f"user_{player_index:06d}"
    platform = random.choice(PLATFORMS)
    country = random.choice(COUNTRIES)

    # Bug: guest -> login identity split.
    # Oyuncu once device_id ile (user_id=None) event atiyor,
    # sonra login olunca yeni bir user_id aliyor ve ESKI event'ler
    # o yeni id'ye baglanmiyor -> ayni kisi iki farkli funnel'da goruntuluyor.
    has_identity_split = random.random() < BUG_RATES["duplicate_user_identity"]
    guest_user_id = f"guest_{uuid.uuid4().hex[:10]}" if has_identity_split else None

    current_ts = install_date
    current_step_user_id = guest_user_id if has_identity_split else user_id

    passed_previous_step = True

    for i, step in enumerate(FUNNEL_STEPS):
        if not passed_previous_step:
            break

        # Bu adima gecis olasiligina gore devam edip etmeyecegine karar ver
        if step != "install":
            conversion = STEP_CONVERSION_RATE[step]
            if random.random() > conversion:
                passed_previous_step = False
                continue

        # Adimlar arasi zaman farki (funnel step'e gore mantikli araliklar)
        gap_minutes = {
            "install": 0,
            "tutorial_complete": random.randint(2, 30),
            "level_1_complete": random.randint(10, 180),
            "first_purchase": random.randint(30, 1440),
            "day7_retention": random.randint(9000, 11000),  # ~7 gun sonrasi
        }[step]

        event_ts = current_ts + timedelta(minutes=gap_minutes)
        current_ts = event_ts

        # Bug: identity split - login sonrasi user_id degisir
        # (tutorial'a kadar guest, sonrasi gercek user_id)
        active_user_id = current_step_user_id
        if has_identity_split and step == "level_1_complete":
            active_user_id = user_id  # login oldu, artik gercek id kullaniliyor

        # Bug: null user_id (device_id ile fallback)
        apply_null_user = random.random() < BUG_RATES["null_user_id"]
        event_user_id = None if apply_null_user else active_user_id

        # Bug: timezone karisikligi
        apply_tz_bug = random.random() < BUG_RATES["timezone_mix"]

        # Bug: tutorial event'i kayboluyor (missing step)
        if step == "tutorial_complete" and random.random() < BUG_RATES["missing_tutorial"]:
            passed_previous_step = True  # ilerlemeye devam ediyor ama event yok
            continue

        # Bug: out-of-order timestamp - bu event'i mantiksizca eskiye at
        final_ts = event_ts
        if random.random() < BUG_RATES["out_of_order"] and i > 0:
            final_ts = event_ts - timedelta(minutes=random.randint(60, 500))

        event = make_event(
            user_id=event_user_id,
            device_id=device_id,
            event_name=step,
            ts=final_ts,
            platform=platform,
            country=country,
            apply_timezone_bug=apply_tz_bug,
        )
        events.append(event)

        # Bug: duplicate event - ayni event ikinci kez, biraz farkli timestamp ile
        if random.random() < BUG_RATES["duplicate_event"]:
            dup_ts = final_ts + timedelta(seconds=random.randint(1, 90))
            dup_event = make_event(
                user_id=event_user_id,
                device_id=device_id,
                event_name=step,
                ts=dup_ts,
                platform=platform,
                country=country,
                apply_timezone_bug=apply_tz_bug,
            )
            events.append(dup_event)

        passed_previous_step = True

    return events


def main():
    print(
        f"Generating events for {NUM_PLAYERS} players over {NUM_DAYS} days...")

    # Gun bazinda event'leri grupla (partition icin)
    events_by_day = {}

    for player_index in range(NUM_PLAYERS):
        install_day_offset = random.randint(0, NUM_DAYS - 1)
        install_date = START_DATE + timedelta(
            days=install_day_offset,
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59),
        )

        player_events = generate_player_events(player_index, install_date)

        for event in player_events:
            event_dt = datetime.fromisoformat(event["event_timestamp"])
            day_key = event_dt.strftime("%Y-%m-%d")
            events_by_day.setdefault(day_key, []).append(event)

    # Her gunu ayri bir JSONL dosyasina yaz (S3 partition yapisini taklit ediyor)
    total_events = 0
    for day_key, events in sorted(events_by_day.items()):
        day_dir = os.path.join(OUTPUT_DIR, f"dt={day_key}")
        os.makedirs(day_dir, exist_ok=True)
        file_path = os.path.join(day_dir, "events.jsonl")

        with open(file_path, "w", encoding="utf-8") as f:
            for event in events:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")

        total_events += len(events)
        print(f"  {day_key}: {len(events)} events -> {file_path}")

    print(f"\nDone. Total events generated: {total_events}")
    print(f"Output directory: {os.path.abspath(OUTPUT_DIR)}")


if __name__ == "__main__":
    main()
