import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wish_core import WishStore, handle_message, parse_seal_request

TODAY = date(2026, 12, 13)


def test_parse_english():
    text, echo, witness = parse_seal_request(
        "Seal my wish: run a 5k | echo: 2027-01-13 | witness: Alex", TODAY)
    assert text == "run a 5k"
    assert echo == date(2027, 1, 13)
    assert witness == "Alex"


def test_parse_chinese_default_echo():
    text, echo, witness = parse_seal_request("封存愿望：学会游泳", TODAY)
    assert text == "学会游泳"
    assert echo == date(2027, 1, 12)
    assert witness == ""


def test_full_workflow(tmp_path):
    store = WishStore(tmp_path / "w.db")
    reply = handle_message(
        store, "user1",
        "Seal my wish: write my first story | echo: 2027-01-13 | witness: Alex", TODAY)
    assert "Sealed." in reply
    assert "XYJ-" in reply
    assert "Witness invitation" in reply
    code = [w for w in reply.split() if w.startswith("XYJ-")][0].strip("—")
    echo_reply = handle_message(store, "user1", f"Echo {code}", TODAY)
    assert "write my first story" in echo_reply
    done = handle_message(store, "user1", f"Fulfilled {code}", TODAY)
    assert "Wish fulfilled" in done
    assert store.get(code).status == "fulfilled"


def test_unknown_code_and_help(tmp_path):
    store = WishStore(tmp_path / "w.db")
    assert "could not find" in handle_message(store, "u", "Echo XYJ-000000", TODAY)
    assert "orange cat" in handle_message(store, "u", "hello", TODAY)


class FakeKV:
    """Mimics uagents ctx.storage: synchronous get/set, string values."""

    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value):
        self.data[key] = value


def test_kv_store_full_workflow():
    from wish_core import KeyValueWishStore

    kv = FakeKV()
    store = KeyValueWishStore(kv)
    reply = handle_message(
        store, "user1",
        "封存愿望：学会游泳 | 回声：2027-01-13 | 见证人：小明", TODAY)
    assert "封存好啦" in reply
    assert "Sealed." not in reply
    code = [w for w in reply.split() if w.startswith("XYJ-")][0].strip("—")
    assert f"wish:{code}" in kv.data
    # A fresh store over the same kv (new hosted invocation) still finds it.
    store2 = KeyValueWishStore(kv)
    assert "学会游泳" in handle_message(store2, "user1", f"回声 {code}", TODAY)
    assert "还愿啦" in handle_message(store2, "user1", f"还愿 {code}", TODAY)
    assert KeyValueWishStore(kv).get(code).status == "fulfilled"
    assert "could not find" in handle_message(store2, "u", "Echo XYJ-000000", TODAY)


def test_chinese_replies_follow_input_language(tmp_path):
    store = WishStore(tmp_path / "w.db")
    reply = handle_message(
        store, "user1",
        "封存愿望：每天跑步运动 | 回声：2027-01-13 | 见证人：小明", TODAY)
    assert "封存好啦" in reply
    assert "橘猫" in reply and "星愿晶" in reply
    assert "回声日期：2027-01-13" in reply
    assert "今天把鞋放在门口" in reply  # Chinese smallest action
    assert "见证人" in reply and "小明" in reply  # Chinese witness invite
    assert "Sealed" not in reply and "Wish code" not in reply
    code = [w for w in reply.split() if w.startswith("XYJ-")][0].strip("—")

    echo_reply = handle_message(store, "user1", f"回声 {code}", TODAY)
    assert "你封存的愿望" in echo_reply
    assert "还有 31 天回声" in echo_reply
    assert "状态：封存中" in echo_reply

    # Same wish asked in English replies in English, action included.
    en_reply = handle_message(store, "user1", f"Echo {code}", TODAY)
    assert "Your sealed wish" in en_reply
    assert "Put your shoes by the door" in en_reply

    done = handle_message(store, "user1", f"还愿 {code}", TODAY)
    assert "还愿啦" in done and "Wish fulfilled" not in done


def test_chinese_help_unknown_and_errors(tmp_path):
    store = WishStore(tmp_path / "w.db")
    assert "我是星愿晶橘猫" in handle_message(store, "u", "你好", TODAY)
    assert "没找到这个愿望码" in handle_message(store, "u", "回声 XYJ-000000", TODAY)
    assert "没找到这个愿望码" in handle_message(store, "u", "还愿 XYJ-000000", TODAY)
    assert "回声日期要在未来" in handle_message(
        store, "u", "封存愿望：学会游泳 | 回声：2026-12-01", TODAY)
    assert "愿望还空着" in handle_message(store, "u", "封存愿望：", TODAY)
    # English help/errors unchanged.
    assert "orange cat" in handle_message(store, "u", "hello", TODAY)
