"""
engine/agents/telegram_dispatcher.py - Telegram Bot Cloud Dispatcher
Delivers finalized daily reels, synchronized SRT subtitles, resource guides,
Instagram captions, and Auto-DM templates directly to a Telegram chat via Telegram Bot API.
Zero new dependencies - uses standard requests library.
"""

import os
import json
from pathlib import Path
from typing import Optional, Dict, Any, Union
import requests


class TelegramDispatcherAgent:
    """Dispatches rendered daily reels and promotional assets to Telegram via Bot API."""

    def __init__(self, bot_token: Optional[str] = None, chat_id: Optional[str] = None):
        self.bot_token = bot_token or os.environ.get("TELEGRAM_BOT_TOKEN")
        self.chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID")

        if not self.bot_token or not self.chat_id:
            try:
                from kaggle_secrets import UserSecretsClient
                secrets = UserSecretsClient()
                if not self.bot_token:
                    self.bot_token = secrets.get_secret("TELEGRAM_BOT_TOKEN")
                    if self.bot_token:
                        os.environ["TELEGRAM_BOT_TOKEN"] = self.bot_token
                if not self.chat_id:
                    self.chat_id = secrets.get_secret("TELEGRAM_CHAT_ID")
                    if self.chat_id:
                        os.environ["TELEGRAM_CHAT_ID"] = self.chat_id
            except Exception:
                pass

    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def _post_message(self, base_url: str, text: str) -> bool:
        """Sends a clean plain-text message chunked to Telegram's 4000-char limit."""
        clean = (text or "").strip()
        if not clean:
            return False
        msg_url = f"{base_url}/sendMessage"
        ok = True
        for chunk in [clean[i:i + 4000] for i in range(0, len(clean), 4000)]:
            r_msg = requests.post(msg_url, data={"chat_id": self.chat_id, "text": chunk}, timeout=30)
            if r_msg.status_code != 200:
                print(f"   ⚠️ sendMessage HTTP {r_msg.status_code}: {r_msg.text[:200]}")
                ok = False
        return ok

    def dispatch_batch(self, batch_dir: Union[str, Path], include_srt: bool = False) -> Dict[str, Any]:
        """Dispatches an exact 5-item Instagram upload bundle per reel in batch_dir to Telegram."""
        if not self.is_configured():
            print("ℹ️ [Telegram] TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not configured; skipping Telegram delivery.")
            return {"status": "SKIPPED_NO_SECRETS", "delivered": 0, "total": 0}

        batch_path = Path(batch_dir).resolve()
        if not batch_path.exists():
            print(f"⚠️ [Telegram] Batch directory not found: {batch_path}")
            return {"status": "NOT_FOUND", "delivered": 0, "total": 0}

        mp4_files = sorted(batch_path.glob("*.mp4"))
        if not mp4_files:
            print(f"ℹ️ [Telegram] No .mp4 reels found in {batch_path}.")
            return {"status": "NO_REELS", "delivered": 0, "total": 0}

        print(f"✈️ [Telegram] Dispatching {len(mp4_files)} reel(s) from '{batch_path.name}' to chat ID {self.chat_id}...")

        base_url = f"https://api.telegram.org/bot{self.bot_token}"
        delivered_count = 0
        total_count = len(mp4_files)

        for idx, mp4_file in enumerate(mp4_files, 1):
            slug = mp4_file.stem
            print(f"\n🚀 [Telegram] Delivering Reel {idx}/{total_count}: {mp4_file.name}...")

            autodm_path = batch_path / f"{slug}_autodm.json"
            autodm_data: Dict[str, Any] = {}
            if autodm_path.exists():
                try:
                    with open(autodm_path, "r", encoding="utf-8") as af:
                        autodm_data = json.load(af)
                except Exception as e_ad:
                    print(f"   ⚠️ Notice reading {autodm_path.name}: {e_ad}")

            title = autodm_data.get("resource_topic") or slug.replace("_", " ").title()
            keyword = str(autodm_data.get("keyword") or "").strip()
            official_url = str(autodm_data.get("official_url") or "").strip()
            cover_path = batch_path / f"{slug}_cover.png"

            # 1. Cover Photo (sendPhoto)
            if cover_path.exists():
                try:
                    with open(cover_path, "rb") as pf:
                        r_photo = requests.post(
                            f"{base_url}/sendPhoto",
                            data={"chat_id": self.chat_id, "caption": f"Reel {idx}/{total_count} Cover — {title}"[:1024]},
                            files={"photo": (cover_path.name, pf, "image/png")},
                            timeout=60,
                        )
                    if r_photo.status_code == 200:
                        print(f"   ✅ [1/5] Cover photo delivered ({cover_path.name})")
                    else:
                        print(f"   ⚠️ sendPhoto HTTP {r_photo.status_code}: {r_photo.text[:200]}")
                except Exception as e_photo:
                    print(f"   ⚠️ sendPhoto error for {cover_path.name}: {e_photo}")

            # 2. Video (sendVideo)
            video_sent = False
            v_file = None
            c_file = None
            try:
                files = {}
                v_file = open(mp4_file, "rb")
                files["video"] = (mp4_file.name, v_file, "video/mp4")
                if cover_path.exists():
                    c_file = open(cover_path, "rb")
                    files["thumbnail"] = (cover_path.name, c_file, "image/png")

                resp = requests.post(
                    f"{base_url}/sendVideo",
                    data={
                        "chat_id": self.chat_id,
                        "caption": f"Reel {idx}/{total_count} Video — {title}"[:1024],
                        "supports_streaming": True,
                    },
                    files=files,
                    timeout=300,
                )
                if resp.status_code == 200:
                    print(f"   ✅ [2/5] Video delivered ({mp4_file.name})")
                    video_sent = True
                else:
                    print(f"   ⚠️ sendVideo HTTP {resp.status_code}: {resp.text[:200]}")
            except Exception as e_vid:
                print(f"   ❌ sendVideo error for {mp4_file.name}: {e_vid}")
            finally:
                if v_file:
                    v_file.close()
                if c_file:
                    c_file.close()

            # 3. Caption Only (1-tap copy, zero headers/dividers)
            try:
                caption_only_file = batch_path / f"{slug}_caption_only.txt"
                caption_fallback_file = batch_path / f"{slug}_caption.txt"
                caption_only = ""
                if caption_only_file.exists():
                    caption_only = caption_only_file.read_text(encoding="utf-8").strip()
                elif caption_fallback_file.exists():
                    lines = [ln for ln in caption_fallback_file.read_text(encoding="utf-8").splitlines() if not ln.startswith("📌 PINNED DEBATE:")]
                    caption_only = "\n".join(lines).strip()
                if caption_only and self._post_message(base_url, caption_only):
                    print("   ✅ [3/5] Caption-only text delivered.")
            except Exception as e_cap:
                print(f"   ⚠️ Caption delivery notice: {e_cap}")

            # 4. Pinned Comment Only (1-tap copy)
            try:
                pinned_file = batch_path / f"{slug}_pinned_comment.txt"
                pinned_text = pinned_file.read_text(encoding="utf-8").strip() if pinned_file.exists() else str(autodm_data.get("pinned_comment_bait") or "").strip()
                if pinned_text and self._post_message(base_url, pinned_text):
                    print("   ✅ [4/5] Pinned comment text delivered.")
            except Exception as e_pin:
                print(f"   ⚠️ Pinned comment delivery notice: {e_pin}")

            # 5. DM Resource Guide (for tool reels) OR 3 witty comment-reply ideas (dad_clash / NO-DM reels)
            guide_path = batch_path / f"{slug}_resource_guide.html"
            is_tool_dm = bool(autodm_data.get("has_resource_link", False) and keyword and keyword.upper() not in {"NONE", "NO-DM", "NODM"})
            if is_tool_dm and guide_path.exists():
                try:
                    dm_kit_file = batch_path / f"{slug}_dm_kit.txt"
                    if dm_kit_file.exists():
                        doc_caption = dm_kit_file.read_text(encoding="utf-8").strip()
                    else:
                        dm_body = str(autodm_data.get("dm_message_template") or "").replace("📖 Complete 1-Page Setup Guide: [DRIVE_GUIDE_LINK]\n\n", "").replace("[DRIVE_GUIDE_LINK]", "").strip()
                        doc_caption = f"Keyword: {keyword}\nURL: {official_url}\n\n{dm_body}".strip()
                    with open(guide_path, "rb") as df:
                        r_doc = requests.post(
                            f"{base_url}/sendDocument",
                            data={"chat_id": self.chat_id, "caption": doc_caption[:1024]},
                            files={"document": (guide_path.name, df)},
                            timeout=60,
                        )
                    if r_doc.status_code == 200:
                        print(f"   ✅ [5/5] Resource guide + DM kit delivered ({guide_path.name})")
                    else:
                        print(f"   ⚠️ sendDocument HTTP {r_doc.status_code}: {r_doc.text[:200]}")
                except Exception as e_doc:
                    print(f"   ⚠️ Resource guide delivery notice: {e_doc}")
            else:
                replies = autodm_data.get("public_comment_replies") or []
                if replies:
                    replies_text = "\n".join(str(r).strip() for r in replies[:3] if str(r).strip())
                    if self._post_message(base_url, replies_text):
                        print("   ✅ [5/5] 3 comment-reply ideas delivered (no-DM reel).")

            # Optional raw .srt only when explicitly requested
            if include_srt:
                srt_path = batch_path / f"{slug}.srt"
                if srt_path.exists():
                    try:
                        with open(srt_path, "rb") as sf:
                            requests.post(
                                f"{base_url}/sendDocument",
                                data={"chat_id": self.chat_id, "caption": f"Subtitles: {srt_path.name}"},
                                files={"document": (srt_path.name, sf)},
                                timeout=60,
                            )
                    except Exception as e_srt:
                        print(f"   ⚠️ SRT delivery notice: {e_srt}")

            if video_sent:
                delivered_count += 1

        print(f"\n✅ [Telegram] Delivered {delivered_count}/{total_count} reels to chat")
        return {
            "status": "DELIVERED" if delivered_count == total_count else "PARTIAL",
            "delivered": delivered_count,
            "total": total_count,
        }

    def dispatch_latest_batch(self, out_dir: Optional[Union[str, Path]] = None) -> Optional[Dict[str, Any]]:
        """Finds the newest out/morning_YYYY_MM_DD batch folder and dispatches all files to Telegram."""
        if out_dir:
            root_out = Path(out_dir).resolve()
        else:
            root_out = Path(__file__).resolve().parent.parent.parent / "out"

        if not root_out.exists():
            print(f"ℹ️ [Telegram] Directory {root_out} does not exist.")
            return None

        # If passed directly a directory containing mp4 files
        if list(root_out.glob("*.mp4")):
            return self.dispatch_batch(root_out)

        batch_folders = sorted(root_out.glob("morning_*"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not batch_folders:
            print("ℹ️ [Telegram] No morning batch folders found in out/.")
            return None

        latest_batch = batch_folders[0]
        return self.dispatch_batch(latest_batch)


if __name__ == "__main__":
    dispatcher = TelegramDispatcherAgent()
    dispatcher.dispatch_latest_batch()
