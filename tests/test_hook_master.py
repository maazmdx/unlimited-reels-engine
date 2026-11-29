from engine.agents.hook_master import HookMasterAgent
from engine.tts_engine import EMOTION_EXAGGERATION_MAP


def test_dad_clash_strips_card_data():
    hm = HookMasterAgent()
    topic = {
        "title": "Dad Discovers 80% Phone Battery Charging Alarm",
        "format_type": "dad_clash",
        "left_character": "dad",
        "right_character": "claude",
        "auto_dm_keyword": "ALARM",
        "scene_preset": "living_room",
    }
    screenplay = hm.craft_reel_screenplay(topic)

    assert screenplay.get("cardData") is None
    assert screenplay.get("proof_steps") == []
    assert screenplay.get("proofImagePath") is None
    assert screenplay.get("logoPath") is None


def test_hook_battle_blocks_free_claim_and_price_mismatch():
    hm = HookMasterAgent()
    captured = {}

    def fake_llm(prompt, sys_inst):
        captured["prompt"] = prompt
        captured["sys"] = sys_inst
        return (
            '{"hooks": ['
            '{"type": "curiosity_gap", "hook": "Bro I got it free today!", "score": 95, "critique": "bad"},'
            '{"type": "contrarian_callout", "hook": "Why am I paying $50 for this?", "score": 90, "critique": "mismatch"},'
            '{"type": "relatable_shock", "hook": "Wait... WeTransfer Pro ($15/mo) charged me again?!", "score": 88, "critique": "ok"}'
            '], "winning_index": 0, "winning_hook": "Bro I got it free today!", "selection_rationale": "test"}'
        )

    hm._call_llm = fake_llm
    res = hm.conduct_hook_battle({
        "title": "LocalSend: Free Wi-Fi File Transfer",
        "format_type": "informative_roast",
        "tool_name": "LocalSend",
        "replaces_paid_app": "WeTransfer Pro ($15/mo)",
        "specific_pain_point": "Emailing files to myself when AirDrop fails",
    })

    assert "WeTransfer Pro ($15/mo)" in captured["prompt"]
    assert "Emailing files to myself" in captured["prompt"]
    assert "got it free" not in res["winning_hook"].lower()
    assert "$50" not in res["hooks"][1]["hook"]
    assert "WeTransfer Pro ($15/mo)" in res["winning_hook"]


def test_chatterbox_emotion_profile_limits():
    for emotion, cfg in EMOTION_EXAGGERATION_MAP.items():
        assert cfg["cfg_weight"] == 0.42, f"{emotion} cfg_weight != 0.42"
        assert cfg["exaggeration"] <= 0.82, f"{emotion} exaggeration > 0.82"


def test_cover_polish_separated_seo_and_5_item_telegram(tmp_path, monkeypatch):
    from PIL import Image
    from engine.agents.scene_director import SceneDirectorAgent
    from engine.agents.seo_master import SEOMasterAgent
    from engine.agents.telegram_dispatcher import TelegramDispatcherAgent

    # 1. Cover polish check
    cover_file = tmp_path / "reel_01_stirling_cover.png"
    Image.new("RGB", (1080, 1920), (30, 41, 59)).save(cover_file)
    sd = SceneDirectorAgent.__new__(SceneDirectorAgent)
    sd._polish_instagram_cover(cover_file, {
        "title": "Stirling-PDF: Free Local PDF Editor",
        "tool_name": "Stirling-PDF",
        "replaces_paid_app": "Adobe Acrobat Pro ($20/mo)",
        "leftCharacterId": "junior_dev",
    })
    assert Image.open(cover_file).size == (1080, 1920)

    # 2. Separated SEO files check (Tool vs Dad)
    seo = SEOMasterAgent()
    seo.api_key = None
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    tool_assets = seo.generate_seo_assets(
        script_data={
            "title": "Stirling-PDF: Free Local PDF Editor",
            "category": "PDF Tools",
            "tool_name": "Stirling-PDF",
            "brand_domain": "stirlingpdf.com",
            "replaces_paid_app": "Adobe Acrobat Pro ($20/mo)",
            "cta_keyword": "PDF",
            "has_resource_link": True,
            "hook": {"headline": "STOP PAYING ADOBE", "subheadline": "Edit PDFs free locally."},
        },
        batch_dir=tmp_path,
        file_prefix="reel_01_stirling",
    )
    cap_only = (tmp_path / "reel_01_stirling_caption_only.txt").read_text(encoding="utf-8")
    pinned = (tmp_path / "reel_01_stirling_pinned_comment.txt").read_text(encoding="utf-8")
    dm_kit = (tmp_path / "reel_01_stirling_dm_kit.txt").read_text(encoding="utf-8")
    assert "📌 PINNED DEBATE" not in cap_only and "===" not in cap_only and "INSTAGRAM CAPTION" not in cap_only
    assert len(pinned.splitlines()) == 1
    assert "PDF" in dm_kit and "https://stirlingpdf.com" in dm_kit
    assert tool_assets["caption_only_path"]

    # Create dummy mp4 + srt for Telegram 5-item dispatch test
    (tmp_path / "reel_01_stirling.mp4").write_bytes(b"mp4")
    (tmp_path / "reel_01_stirling.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n", encoding="utf-8")

    # Dad reel (no-DM)
    seo.generate_seo_assets(
        script_data={
            "title": "Dad Installed 4 RAM Boosters",
            "category": "Tech Humor",
            "format_type": "dad_clash",
            "leftCharacterId": "dad",
            "has_resource_link": False,
            "hook": {"headline": "DAD VS AI", "subheadline": "Four fake cleaner apps."},
        },
        batch_dir=tmp_path,
        file_prefix="reel_02_dad",
    )
    assert not (tmp_path / "reel_02_dad_dm_kit.txt").exists()
    (tmp_path / "reel_02_dad.mp4").write_bytes(b"mp4")
    (tmp_path / "reel_02_dad_cover.png").write_bytes(cover_file.read_bytes())

    # 3. Verify exact 5-item Telegram dispatch order (and zero .srt)
    calls = []

    class _Resp:
        status_code = 200
        text = "ok"

    def fake_post(url, data=None, files=None, timeout=None):
        endpoint = url.rsplit("/", 1)[-1]
        file_keys = list((files or {}).keys())
        file_names = [v[0] for v in (files or {}).values()]
        calls.append((endpoint, data, file_keys, file_names))
        return _Resp()

    monkeypatch.setattr("engine.agents.telegram_dispatcher.requests.post", fake_post)
    tg = TelegramDispatcherAgent(bot_token="tok", chat_id="123")
    res = tg.dispatch_batch(tmp_path)
    assert res["delivered"] == 2
    endpoints = [c[0] for c in calls]
    assert endpoints == [
        "sendPhoto", "sendVideo", "sendMessage", "sendMessage", "sendDocument",
        "sendPhoto", "sendVideo", "sendMessage", "sendMessage", "sendMessage",
    ]
    assert not any(fname.endswith(".srt") for _, _, _, fnames in calls for fname in fnames)
