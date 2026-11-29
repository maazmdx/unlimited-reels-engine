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
