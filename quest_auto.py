#!/usr/bin/env python3
"""
CTDOTEAM - Discord Quest Auto-Completer v2.0
เวอร์ชันที่ปรับปรุงแล้ว - ใช้งานง่ายและเสถียรกว่าเดิม
"""

import traceback

import requests
import time
import json
import random
import sys
import os
import re
import base64
from datetime import datetime, timezone
from typing import Optional
from pathlib import Path

# ── Config ─────────────────────────────────────────────────────────────────────
API_BASE = "https://discord.com/api/v9"
POLL_INTERVAL = 60          # วินาทีระหว่างสแกน quest
HEARTBEAT_INTERVAL = 30     # วินาทีระหว่าง heartbeat calls
AUTO_ACCEPT = True           # auto-enroll ใน quest ทั้งหมด
LOG_PROGRESS = True
DEBUG = False               # verbose debug logging (ปิดเพื่อลด noise)

SUPPORTED_TASKS = [
    "WATCH_VIDEO",
    "PLAY_ON_DESKTOP",
    "STREAM_ON_DESKTOP",
    "PLAY_ACTIVITY",
    "WATCH_VIDEO_ON_MOBILE",
]


# ── Logging ────────────────────────────────────────────────────────────────────
class Colors:
    RESET  = "\033[0m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    RED    = "\033[91m"
    CYAN   = "\033[96m"
    BOLD   = "\033[1m"
    DIM    = "\033[2m"


def log(msg: str, level: str = "info"):
    """พิมพ์ log พร้อม timestamp และสี"""
    ts = datetime.now().strftime("%H:%M:%S")
    prefix = {
        "info":     f"{Colors.CYAN}[INFO]{Colors.RESET}",
        "ok":       f"{Colors.GREEN}[  OK]{Colors.RESET}",
        "warn":     f"{Colors.YELLOW}[WARN]{Colors.RESET}",
        "error":    f"{Colors.RED}[ ERR]{Colors.RESET}",
        "progress": f"{Colors.DIM}[PROG]{Colors.RESET}",
        "debug":    f"{Colors.DIM}[DBG ]{Colors.RESET}",
    }.get(level, f"[{level.upper()}]")

    if level == "debug" and not DEBUG:
        return
    print(f"{ts} {prefix} {msg}")


# ── Compile regex patterns once ────────────────────────────────────────────────
_ASSET_PATTERN = re.compile(r'/assets/([a-f0-9]+)\.js')
_BUILD_NUMBER_PATTERN = re.compile(r'buildNumber["\s:]+["\s]*(\d{5,7})')


def fetch_latest_build_number() -> int:
    """Scrape Discord web app to get the latest client_build_number."""
    FALLBACK = 504649
    
    try:
        log("กำลังดึง build number ใหม่ล่าสุดจาก Discord...", "info")
        
        ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        r = requests.get(
            "https://discord.com/app", 
            headers={"User-Agent": ua}, 
            timeout=15,
            allow_redirects=True
        )
        
        if r.status_code != 200:
            log(f"ไม่สามารถดึงหน้า Discord ได้ ({r.status_code}), ใช้ fallback", "warn")
            return FALLBACK

        # หา asset JS files
        scripts = _ASSET_PATTERN.findall(r.text)
        if not scripts:
            scripts_alt = re.findall(
                r'src="(/assets/[^"]+\.js)"', 
                r.text
            )
            scripts = [s.split('/')[-1].replace('.js', '') for s in scripts_alt]

        if not scripts:
            log("ไม่พบ JS assets, ใช้ fallback", "warn")
            return FALLBACK

        # ลองดึง build number จากแต่ละ asset
        for asset_hash in scripts[-5:]:
            try:
                ar = requests.get(
                    f"https://discord.com/assets/{asset_hash}.js",
                    headers={"User-Agent": ua}, 
                    timeout=15,
                    allow_redirects=True
                )
                
                if _BUILD_NUMBER_PATTERN.search(ar.text):
                    bn = int(_BUILD_NUMBER_PATTERN.search(ar.text).group(1))
                    log(f"Build number: {Colors.BOLD}{bn}{Colors.RESET}", "ok")
                    return bn
                    
            except Exception:
                continue

        log(f"ไม่พบ build number, ใช้ fallback {FALLBACK}", "warn")
        return FALLBACK
        
    except Exception as e:
        log(f"ข้อผิดพลาดในการดึง build number: {e}, ใช้ fallback {FALLBACK}", "warn")
        return FALLBACK


def make_super_properties(build_number: int) -> str:
    """สร้าง X-Super-Properties header แบบ base64"""
    obj = {
        "os": "Windows",
        "browser": "Discord Client",
        "release_channel": "stable",
        "client_version": "1.0.9175",
        "os_version": "10.0.26100",
        "os_arch": "x64",
        "app_arch": "x64",
        "system_locale": "en-US",
        "browser_user_agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "discord/1.0.9175 Chrome/128.0.6613.186 "
            "Electron/32.2.7 Safari/537.36"
        ),
        "browser_version": "32.2.7",
        "client_build_number": build_number,
        "native_build_number": 59498,
        "client_event_source": None,
    }
    return base64.b64encode(json.dumps(obj).encode()).decode()


# ── HTTP helpers ────────────────────────────────────────────────────────────────
class DiscordAPI:
    def __init__(self, token: str, build_number: int):
        """ตรวจสอบและ validate token ก่อนสร้าง session"""
        
        # Validate token
        if not token or len(token) < 20 or len(token) > 100:
            log(f"Token ไม่ถูกต้อง (ความยาวต้องระหว่าง 20-100 ตัวอักษร)", "error")
        self.token = token
        self.session = requests.Session()
        
        ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "discord/1.0.9175 Chrome/128.0.6613.186 "
            "Electron/32.2.7 Safari/537.36"
        )
        
        sp = make_super_properties(build_number)
        
        self.session.headers.update({
            "Authorization": token,
            "Content-Type": "application/json",
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "User-Agent": ua,
            "X-Super-Properties": sp,
            "X-Discord-Locale": "en-US",
            "X-Discord-Timezone": "Asia/Ho_Chi_Minh",
            "Origin": "https://discord.com",
            "Referer": "https://discord.com/channels/@me",
        })
        
        # ตรวจสอบ token
        try:
            r = self.get("/users/@me")
            if r.status_code == 200:
                user = r.json()
                name = user.get("username", "?")
                log(f"เข้าสู่ระบบ: {Colors.BOLD}{name}{Colors.RESET} (ID: {user['id']})", "ok")
            else:
                log(f"Token ไม่ถูกต้อง (status {r.status_code})", "error")
        except Exception as e:
            log(f"ไม่สามารถเชื่อมต่อ Discord ได้: {e}", "error")

    def get(self, path: str, **kwargs) -> requests.Response:
        url = f"{API_BASE}{path}"
        log(f"GET {path}", "debug")
        r = self.session.get(url, timeout=15, allow_redirects=True, **kwargs)
        log(f"  -> {r.status_code} ({len(r.content)} bytes)", "debug")
        return r

    def post(self, path: str, payload: Optional[dict] = None, **kwargs) -> requests.Response:
        url = f"{API_BASE}{path}"
        log(f"POST {path}", "debug")
        r = self.session.post(url, json=payload, timeout=15, allow_redirects=True, **kwargs)
        log(f"  -> {r.status_code} ({len(r.content)} bytes)", "debug")
        return r

    def validate_token(self) -> bool:
        """ตรวจสอบว่า token ยังใช้งานได้"""
        try:
            r = self.get("/users/@me")
            if r.status_code == 200:
                user = r.json()
                log(f"Token มีผลใช้งาน (username: {user.get('username', '?')})", "ok")
                return True
            else:
                log(f"Token ไม่ถูกต้อง (status {r.status_code})", "error")
                return False
        except Exception as e:
            log(f"ไม่สามารถเชื่อมต่อ Discord ได้: {e}", "error")
            return False


# ── Quest helpers ────────────────────────────────────────────────────────────────
def _get(d, *keys):
    """Get value from dict trying multiple key names"""
    if d is None:
        return None
    for k in keys:
        if k in d:
            return d[k]
    return None

def get_task_config(quest: dict) -> Optional[dict]:
    cfg = quest.get("config", {})
    return _get(cfg, "taskConfig", "task_config", "taskConfigV2", "task_config_v2")

def get_quest_name(quest: dict) -> str:
    """ดึงชื่อ quest จากหลายแหล่ง"""
    cfg = quest.get("config", {})
    msgs = cfg.get("messages", {})
    
    name = _get(msgs, "questName", "quest_name")
    if name:
        return name.strip()
        
    game = _get(msgs, "gameTitle", "game_title")
    if game:
        return game.strip()
        
    app_name = cfg.get("application", {}).get("name")
    if app_name:
        return app_name
        
    return f"Quest#{quest.get('id', '?')}"

def get_expires_at(quest: dict) -> Optional[str]:
    cfg = quest.get("config", {})
    return _get(cfg, "expiresAt", "expires_at")

def is_completable(quest: dict) -> bool:
    """ตรวจสอบว่า quest นี้สามารถทำเสร็จได้หรือไม่"""
    expires = get_expires_at(quest)
    if expires:
        try:
            exp_dt = datetime.fromisoformat(expires.replace("Z", "+00:00"))
            if exp_dt <= datetime.now(timezone.utc):
                return False
        except Exception:
            pass

    tc = get_task_config(quest)
    if not tc or "tasks" not in tc:
        return False

    tasks = tc["tasks"]
    # ตรวจสอบว่ามี task ที่รองรับหรือไม่
    for t in SUPPORTED_TASKS:
        if tasks.get(t) is not None:
            return True
            
    return False

def get_task_type(quest: dict) -> Optional[str]:
    """ดึง type ของ task จาก quest"""
    tc = get_task_config(quest)
    if not tc or "tasks" not in tc:
        return None
        
    for t in SUPPORTED_TASKS:
        if tc["tasks"].get(t) is not None:
            return t
            
    return None

def get_seconds_needed(quest: dict) -> int:
    """ดึงเวลาที่ต้องใช้ในการทำ quest"""
    task_type = get_task_type(quest)
    if not task_type:
        return 0
        
    tc = get_task_config(quest)
    return tc["tasks"][task_type].get("target", 0)

def get_seconds_done(quest: dict) -> float:
    """ดึงเวลาที่ทำเสร็จแล้ว"""
    task_type = get_task_type(quest)
    if not task_type:
        return 0
        
    us = _get(quest, "userStatus", "user_status")
    progress = us.get("progress", {}) or {}
    return progress.get(task_type, {}).get("value", 0)

def is_enrolled(quest: dict) -> bool:
    """ตรวจสอบว่าผู้ใช้ได้ลงทะเบียน quest นี้แล้วหรือยัง"""
    us = _get(quest, "userStatus", "user_status")
    return bool(_get(us, "enrolledAt", "enrolled_at"))

def is_completed(quest: dict) -> bool:
    """ตรวจสอบว่า quest นี้เสร็จสมบูรณ์แล้วหรือไม่"""
    us = _get(quest, "userStatus", "user_status")
    return bool(_get(us, "completedAt", "completed_at"))


# ── Core logic ────────────────────────────────────────────────────────────────────
class QuestAutocompleter:
    def __init__(self, api: DiscordAPI):
        self.api = api
        self.completed_ids: set = set()

    # ── Fetch quests ────────────────────────────────────────────────────────────────
    def fetch_quests(self) -> list:
        """ดึงรายการ quest ทั้งหมด"""
        try:
            r = self.api.get("/quests/@me")

            if r.status_code == 200:
                data = r.json()
                
                # ข้อมูลอาจเป็น dict หรือ list
                if isinstance(data, dict):
                    quests = data.get("quests", []) or []
                    excluded = data.get("excluded_quests", [])
                    blocked = _get(data, "quest_enrollment_blocked_until")
                    log(f"ข้อมูล quest: {type(quests)} - {len(quests) if isinstance(quests, list) else 'N/A'} รายการ", "debug")
                    
                    if blocked:
                        log(f"Enrollment ถูก block จนกว่าจะถึง: {blocked}", "warn")
                    return quests
                elif isinstance(data, list):
                    return data
                    
                else:
                    # ถ้าข้อมูลเป็น string หรือ type อื่น → treat as empty
                    log("ข้อมูล quest มี format ไม่ถูกต้อง", "warn")
                    return []

            elif r.status_code == 429:
                retry_after = _get(r.json(), "retry_after", None) or 10
                log(f"ถูก rate limit – รอ {retry_after} วินาที", "warn")
                time.sleep(retry_after)
                return self.fetch_quests()
                
            else:
                log(f"Fetch quest ล้มเหลว ({r.status_code}): {r.text[:200]}", "warn")
                return []

        except Exception as e:
            log(f"ข้อผิดพลาดในการดึง quests: {e}", "error")
            if DEBUG:
                traceback.print_exc()
                
            # ถ้ามี error ให้ลอง fetch อีกครั้ง (retry)
            time.sleep(5)
            return self.fetch_quests()

    # ── Auto-accept ────────────────────────────────────────────────────────────────
    def enroll_quest(self, quest: dict) -> bool:
        """ลงทะเบียน quest"""
        name = get_quest_name(quest)
        qid = quest["id"]

        for attempt in range(1, 4):
            try:
                r = self.api.post(f"/quests/{qid}/enroll", {
                    "location": 11,
                    "is_targeted": False,
                    "metadata_raw": None,
                    "metadata_sealed": None,
                    "traffic_metadata_raw": quest.get("traffic_metadata_raw"),
                    "traffic_metadata_sealed": quest.get("traffic_metadata_sealed"),
                })

                if r.status_code == 429:
                    retry_after = _get(r.json(), "retry_after", None) or 5
                    wait = min(60, retry_after * 2)  # Exponential backoff!
                    log(f"Rate limit รับ \"{name}\" (lần {attempt}/3) – รอ {wait} วินาที", "warn")
                    time.sleep(wait)
                    continue

                if r.status_code in (200, 201, 204):
                    log(f"ลงทะเบียนสำเร็จ: {Colors.BOLD}{name}{Colors.RESET}", "ok")
                    return True

                log(f"ลงทะเบียน \"{name}\" ล้มเหลว ({r.status_code}): {r.text[:200]}", "warn")
                return False

            except Exception as e:
                log(f"ข้อผิดพลาดในการลงทะเบียน \"{name}\": {e}", "error")
                return False

        log(f"ข้าม \"{name}\" หลังจาก 3 ครั้งล้มเหลว", "warn")
        return False

    def auto_accept(self, quests: list) -> list:
        """ลงทะเบียน quest ทั้งหมดที่ยังไม่ได้ลงทะเบียน"""
        if not AUTO_ACCEPT:
            return quests

        unaccepted = [
            q for q in quests
            if not is_enrolled(q) and not is_completed(q) and is_completable(q)
        ]

        if not unaccepted:
            return quests

        log(f"พบ {len(unaccepted)} quest ที่ยังไม่ได้ลงทะเบียน – กำลัง auto-accept...", "info")

        for q in unaccepted:
            self.enroll_quest(q)
            time.sleep(3)  # ป้องกัน rate limit

        time.sleep(2)
        return self.fetch_quests()

    # ── Complete tasks (unified function) ────────────────────────────────────────
    def complete_task(self, quest: dict, task_type: str):
        """ฟังก์ชันรวมสำหรับทำทุก type ของ task"""
        name = get_quest_name(quest)
        qid = quest["id"]
        
        seconds_needed = get_seconds_needed(quest)
        seconds_done = get_seconds_done(quest)

        remaining = max(0, seconds_needed - seconds_done)
        log(
            f"🎯 {task_type}: {Colors.BOLD}{name}{Colors.RESET} "
            f"(~{remaining // 60} นาทีที่เหลือ)",
            "info"
        )

        # ใช้ exponential backoff สำหรับ heartbeat calls
        base_interval = min(HEARTBEAT_INTERVAL, 60)
        
        while seconds_done < seconds_needed:
            try:
                # เพิ่ม delay เล็กน้อยก่อนส่งแต่ละครั้งเพื่อลด rate limit
                time.sleep(0.1)
                r = self.api.post(f"/quests/{qid}/heartbeat", {
                    "stream_key": f"call:0:{random.randint(1000, 30000)}",
                    "terminal": False,
                })

                if r.status_code == 200:
                    body = r.json()
                    progress_data = body.get("progress", {}) or {}
                    
                    # อัพเดท seconds_done จาก response
                    for key in progress_data:
                        value = progress_data[key].get("value", 0)
                        if isinstance(value, (int, float)):
                            seconds_done = max(seconds_done, value)
                            
                    log(f"  [{name}] {seconds_done:.0f}/{seconds_needed}s", "progress")

                    # ตรวจสอบว่าเสร็จแล้วหรือยัง
                    if body.get("completed_at") or seconds_done >= seconds_needed:
                        log(f"✅ สำเร็จ: {Colors.BOLD}{name}{Colors.RESET}", "ok")
                        return

                elif r.status_code == 429:
                    retry_after = _get(r.json(), "retry_after", None) or 10
                    # Exponential backoff: เพิ่มเวลาตามความถี่
                    wait_time = min(60, retry_after * 2)
                    log(f"  Rate limit – รอ {wait_time} วินาที", "warn")
                    time.sleep(wait_time)
                    continue
                    
                else:
                    log(f"  Heartbeat ล้มเหลว ({r.status_code}): {r.text[:200]}", "warn")

            except Exception as e:
                log(f"  ข้อผิดพลาด heartbeat: {e}", "error")

            # Sleep ตาม interval (แต่ไม่ sleep นานเกินไป)
            time.sleep(min(base_interval, 60))

        # ส่ง terminal = True เพื่อแจ้งว่าเสร็จแล้ว
        try:
            self.api.post(f"/quests/{qid}/heartbeat", {
                "stream_key": f"call:0:{random.randint(1000, 30000)}",
                "terminal": True,
            })
        except Exception:
            pass
            
        log(f"✅ สำเร็จ: {Colors.BOLD}{name}{Colors.RESET}", "ok")

    # ── Process a single quest ────────────────────────────────────────────────────────
    def process_quest(self, quest: dict):
        """ประมวลผล quest เดียว"""
        qid = quest.get("id")
        name = get_quest_name(quest)
        task_type = get_task_type(quest)

        if not task_type:
            log(f"\"{name}\" – ไม่มี task type ที่รองรับ, ข้าม", "warn")
            return

        if qid in self.completed_ids:
            return

        log(f"━━━ เริ่ม: {Colors.BOLD}{name}{Colors.RESET} (task: {task_type}) ━━━", "info")

        # เรียกฟังก์ชันรวม
        self.complete_task(quest, task_type)

        self.completed_ids.add(qid)

    # ── Main loop ────────────────────────────────────────────────────────────────
    def run(self):
        """ลูปหลัก - ทำงานตลอดไป"""
        log("=" * 60, "info")
        log(f"{Colors.BOLD}Discord Quest Auto-Completer v2.0{Colors.RESET}", "info")
        log(f"Auto-accept: {'BẬT' if AUTO_ACCEPT else 'TẮT'}  |  Poll: {POLL_INTERVAL}s", "info")
        log("=" * 60, "info")

        cycle = 0
        while True:
            cycle += 1
            log(f"── สแกนครั้งที่ #{cycle} ──", "info")

            quests = self.fetch_quests()
            total = len(quests)

            if not quests:
                log("ไม่มี quest อะไรเลย", "info")
            else:
                enrolled_count = sum(1 for q in quests if is_enrolled(q))
                completed_count = sum(1 for q in quests if is_completed(q))
                completable_count = sum(1 for q in quests if is_completable(q))

                log(
                    f"รวม: {total} quest | Enrolled: {enrolled_count} | "
                    f"Completed: {completed_count} | Completable: {completable_count}",
                    "info"
                )

                # แสดงสถานะของแต่ละ quest
                for q in quests[:10]:  # แสดงแค่ 10 ตัวแรกเพื่อลด noise
                    name = get_quest_name(q)
                    task = get_task_type(q) or "?"
                    
                    if is_completed(q):
                        status = f"{Colors.GREEN}✓{Colors.RESET}"
                    elif is_enrolled(q):
                        status = f"{Colors.YELLOW}▶{Colors.RESET}"
                    else:
                        status = f"{Colors.DIM}○{Colors.RESET}"
                        
                    log(f"  {status} {name} [{task}]", "info")

                # Auto-accept quests ใหม่
                quests = self.auto_accept(quests)

                # กรอง quest ที่ต้องทำ
                actionable = [
                    q for q in quests
                    if is_enrolled(q) and not is_completed(q) and is_completable(q)
                    and q.get("id") not in self.completed_ids
                ]

                if actionable:
                    log(f"\n{len(actionable)} quest(s) ที่ต้องทำ:", "info")
                    for q in actionable[:5]:  # แสดงแค่ 5 ตัวแรก
                        self.process_quest(q)
                else:
                    log("ไม่มี quest อะไรที่ต้องทำในขณะนี้", "info")

            log(f"\nรอ {POLL_INTERVAL} วินาที... (Ctrl+C เพื่อหยุด)\n", "info")
            time.sleep(POLL_INTERVAL)


# ── Entry point ────────────────────────────────────────────────────────────────
def main():
    """จุดเริ่มต้น - รับ token และเริ่มทำงาน"""
    print(f"""
{Colors.BOLD}{Colors.CYAN}╔══════════════════════════════════════════════╗
║     Discord Quest Auto-Completer v2.0        ║
║  สแกนอัตโนมัติ · ลงทะเบียนอัตโนมัติ · ทำเสร็จอัตโนมัติ ║
╚══════════════════════════════════════════════╝{Colors.RESET}
""")

    # รับ token จากหลายแหล่ง (ลำดับความสำคัญ)
    if len(sys.argv) > 1:
        token = sys.argv[1].strip()
        log("รับ token จาก command line", "info")
    elif Path(".token").exists():
        with open(".token", "r") as f:
            token = f.read().strip()
        log("อ่าน token จากไฟล์ .token", "info")
    else:
        token = input(f"{Colors.BOLD}กรุณากรอก Discord Token: {Colors.RESET}").strip()

    if not token:
        log("Token ว่างเปล่า – ออก", "error")
        sys.exit(1)

    # ดึง build number
    build_number = fetch_latest_build_number()
    
    # สร้าง API client และตรวจสอบ token
    api = DiscordAPI(token, build_number)
    
    if not api.validate_token():
        log("Token ไม่ถูกต้องหรือหมดอายุ", "error")
        sys.exit(1)

    completer = QuestAutocompleter(api)

    try:
        completer.run()
    except KeyboardInterrupt:
        print()
        log("หยุดการทำงานแล้ว", "info")
        sys.exit(0)


if __name__ == "__main__":
    main()
