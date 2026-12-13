"""Core logic for Xingyuanjing Wish Echo.

The orange cat does a real job inside an ASI:One conversation: it seals a
wish into a persistent record, plans the smallest next action and check-in
dates, issues a retrieval code, prepares a witness invitation, and can
retrieve or close the wish later. No custom frontend is required.
"""
import hashlib
import json
import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

DEFAULT_ECHO_DAYS = 30

ACTION_RULES: list[tuple[tuple[str, ...], str, str]] = [
    (("run", "exercise", "fitness", "跑步", "运动", "减肥"),
     "Put your shoes by the door and walk for 10 minutes today.",
     "今天把鞋放在门口，出门走 10 分钟就好。"),
    (("write", "book", "novel", "写", "小说", "文章"),
     "Write for 10 minutes today; stop mid-sentence so tomorrow is easy to start.",
     "今天先写 10 分钟，停在半句话上，明天就容易接着写了。"),
    (("learn", "study", "english", "学", "英语", "考试"),
     "Study one small lesson for 15 minutes today and note one thing you learned.",
     "今天学一小节，15 分钟就好，再记下学会的一件事。"),
    (("save", "money", "budget", "存钱", "赚钱", "收入"),
     "Move a small amount into savings today, even if it is only the price of a coffee.",
     "今天先存一小笔，哪怕只是一杯咖啡的钱。"),
    (("job", "career", "work", "工作", "求职", "升职"),
     "Spend 15 minutes today updating one line of your resume or sending one message.",
     "今天花 15 分钟，改简历上的一行，或者发一条消息。"),
    (("friend", "family", "mom", "dad", "朋友", "家人", "妈妈", "爸爸"),
     "Send one warm message today to the person this wish is about.",
     "今天给愿望里惦记的那个人，发一条暖暖的消息。"),
    (("sleep", "health", "rest", "睡觉", "健康", "休息"),
     "Set tonight's lights-out time now and put your phone to charge outside reach.",
     "现在定好今晚的熄灯时间，把手机放到够不着的地方充电。"),
]


def detect_lang(text: str) -> str:
    """Reply in the language the user wrote in: any Chinese -> Chinese."""
    return "zh" if re.search(r"[一-鿿]", text) else "en"


@dataclass
class Wish:
    code: str
    owner: str
    text: str
    echo_date: date
    witness: str
    smallest_action: str
    status: str = "sealed"

    def to_dict(self) -> dict:
        return {"code": self.code, "owner": self.owner, "text": self.text,
                "echo_date": self.echo_date.isoformat(), "witness": self.witness,
                "smallest_action": self.smallest_action, "status": self.status}

    @classmethod
    def from_dict(cls, d: dict) -> "Wish":
        return cls(d["code"], d["owner"], d["text"], date.fromisoformat(d["echo_date"]),
                   d.get("witness", ""), d["smallest_action"], d.get("status", "sealed"))

    def check_ins(self, today: date) -> list[date]:
        span = max((self.echo_date - today).days, 0)
        points = {today + timedelta(days=7), today + timedelta(days=span // 2), self.echo_date}
        return sorted(d for d in points if today < d <= self.echo_date)


class WishStore:
    def __init__(self, db_path: str | Path = "wishes.db"):
        self.db_path = str(db_path)
        with self._connect() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS wishes (
                    code TEXT PRIMARY KEY, owner TEXT NOT NULL, text TEXT NOT NULL,
                    echo_date TEXT NOT NULL, witness TEXT NOT NULL DEFAULT '',
                    smallest_action TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'sealed'
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def seal(self, owner: str, text: str, echo_date: date, witness: str = "") -> Wish:
        text = text.strip()
        if not text:
            raise ValueError("A wish cannot be empty.")
        if echo_date <= date.today():
            raise ValueError("The echo date must be in the future.")
        code = "XYJ-" + secrets.token_hex(3).upper()
        wish = Wish(code, owner, text, echo_date, witness.strip(), smallest_action(text))
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO wishes VALUES (?, ?, ?, ?, ?, ?, ?)",
                (wish.code, wish.owner, wish.text, wish.echo_date.isoformat(),
                 wish.witness, wish.smallest_action, wish.status),
            )
        return wish

    def get(self, code: str) -> Wish | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM wishes WHERE code = ?", (code.upper(),)).fetchone()
        if not row:
            return None
        return Wish(row[0], row[1], row[2], date.fromisoformat(row[3]), row[4], row[5], row[6])

    def fulfil(self, code: str) -> Wish | None:
        wish = self.get(code)
        if not wish:
            return None
        with self._connect() as conn:
            conn.execute("UPDATE wishes SET status = 'fulfilled' WHERE code = ?", (wish.code,))
        wish.status = "fulfilled"
        return wish


class KeyValueWishStore:
    """Wish store on a key-value backend (Agentverse Agent Storage).

    Hosted agents reset globals between invocations and have no durable
    local disk, so wishes live in ctx.storage: one JSON record per wish
    under key "wish:<CODE>". The kv object only needs get(key)/set(key,
    value) — uagents' ctx.storage provides exactly that, synchronously.
    """

    def __init__(self, kv):
        self.kv = kv

    def seal(self, owner: str, text: str, echo_date: date, witness: str = "") -> Wish:
        text = text.strip()
        if not text:
            raise ValueError("A wish cannot be empty.")
        if echo_date <= date.today():
            raise ValueError("The echo date must be in the future.")
        code = "XYJ-" + secrets.token_hex(3).upper()
        wish = Wish(code, owner, text, echo_date, witness.strip(), smallest_action(text))
        self.kv.set(f"wish:{code}", json.dumps(wish.to_dict(), ensure_ascii=False))
        return wish

    def get(self, code: str) -> Wish | None:
        raw = self.kv.get(f"wish:{code.upper()}")
        if not raw:
            return None
        return Wish.from_dict(json.loads(raw) if isinstance(raw, str) else raw)

    def fulfil(self, code: str) -> Wish | None:
        wish = self.get(code)
        if not wish:
            return None
        wish.status = "fulfilled"
        self.kv.set(f"wish:{wish.code}", json.dumps(wish.to_dict(), ensure_ascii=False))
        return wish


def smallest_action(text: str, lang: str = "en") -> str:
    lowered = text.lower()
    for keywords, action_en, action_zh in ACTION_RULES:
        if any(k in lowered for k in keywords):
            return action_zh if lang == "zh" else action_en
    if lang == "zh":
        return "今天朝这个愿望迈一小步，10 分钟就好，小到不会想拒绝的那种。"
    return "Take one 10-minute step toward this wish today, small enough that you cannot say no."


def parse_seal_request(message: str, today: date | None = None) -> tuple[str, date, str]:
    """Parse 'seal my wish: ... | echo: YYYY-MM-DD | witness: name' (EN or ZH)."""
    today = today or date.today()
    body = re.sub(
        r"^(seal( my)? wish|封存(我的)?愿望|许愿)\s*[:：]?\s*", "", message.strip(), flags=re.I
    )
    parts = [p.strip() for p in re.split(r"[|｜]", body)]
    wish_text = parts[0] if parts else ""
    echo_date = today + timedelta(days=DEFAULT_ECHO_DAYS)
    witness = ""
    for part in parts[1:]:
        m = re.match(r"(echo|回声(日期)?)\s*[:：]\s*(\d{4}-\d{2}-\d{2})", part, flags=re.I)
        if m:
            echo_date = date.fromisoformat(m.group(3))
            continue
        m = re.match(r"(witness|见证人)\s*[:：]\s*(.+)", part, flags=re.I)
        if m:
            witness = m.group(2).strip()
    return wish_text, echo_date, witness


def witness_invite(wish: Wish, lang: str = "en") -> str:
    if lang == "zh":
        who = wish.witness or "朋友"
        return (
            f"{who}，我把一个愿望封存进星愿晶啦，橘猫替我守着它一直亮着："
            f"「{wish.text}」它会在 {wish.echo_date.isoformat()} 回声到我身边。"
            f"你愿意做我的见证人吗？那天记得问问我，愿望走到哪一步了。"
            f"我的愿望码是 {wish.code}。"
        )
    who = wish.witness or "friend"
    return (
        f"Hi {who}, I sealed a wish with the Xingyuanjing orange cat: "
        f"\"{wish.text}\" It echoes back on {wish.echo_date.isoformat()}. "
        f"Will you be my witness and ask me how it went that day? "
        f"My wish code is {wish.code}."
    )


_SEAL_ERRORS_ZH = {
    "A wish cannot be empty.": "愿望还空着呢，先写下你想封存的那句话吧。",
    "The echo date must be in the future.": "回声日期要在未来哦，挑一个还没到的日子。",
}


def handle_message(store, owner: str, message: str, today: date | None = None) -> str:
    today = today or date.today()
    text = message.strip()
    lowered = text.lower()
    lang = detect_lang(text)
    zh = lang == "zh"

    code_match = re.search(r"XYJ-[0-9A-F]{6}", text.upper())
    if code_match and any(k in lowered for k in ("fulfil", "fulfill", "done", "achieved", "实现", "完成", "还愿")):
        wish = store.fulfil(code_match.group(0))
        if not wish:
            return ("没找到这个愿望码呢，核对一下再发给我吧。" if zh
                    else "I could not find that wish code. Check it and try again.")
        if zh:
            return (f"还愿啦，星愿晶轻轻打开了：「{wish.text}」"
                    f"谢谢你让橘猫替你守着它、一直亮着。愿望码 {wish.code} 就此收好，圆满啦。")
        return (f"Wish fulfilled. The crystal opens: \"{wish.text}\" "
                f"Thank you for letting the orange cat keep it lit. Code {wish.code} is now closed.")
    if code_match and any(k in lowered for k in ("echo", "retrieve", "show", "check", "回声", "查看", "找回")):
        wish = store.get(code_match.group(0))
        if not wish:
            return ("没找到这个愿望码呢，核对一下再发给我吧。" if zh
                    else "I could not find that wish code. Check it and try again.")
        days = (wish.echo_date - today).days
        if zh:
            when = f"还有 {days} 天回声" if days > 0 else "回声的日子到啦"
            status = "已实现" if wish.status == "fulfilled" else "封存中，橘猫守着呢"
            return (f"你封存的愿望：「{wish.text}」\n"
                    f"回声日期：{wish.echo_date.isoformat()}（{when}）。\n"
                    f"最小下一步：{smallest_action(wish.text, lang)}\n"
                    f"状态：{status}。")
        when = f"echoes in {days} day(s)" if days > 0 else "echo day is here"
        return (f"Your sealed wish: \"{wish.text}\"\nEcho date: {wish.echo_date.isoformat()} ({when}).\n"
                f"Smallest next action: {smallest_action(wish.text, lang)}\nStatus: {wish.status}.")

    if re.match(r"(seal|封存|许愿)", lowered):
        wish_text, echo_date, witness = parse_seal_request(text, today)
        try:
            wish = store.seal(owner, wish_text, echo_date, witness)
        except ValueError as exc:
            if zh:
                return "还差一点没封上：" + _SEAL_ERRORS_ZH.get(str(exc), "再检查一下愿望和日期吧。")
            return f"I could not seal that yet: {exc}"
        check_ins = ", ".join(d.isoformat() for d in wish.check_ins(today))
        if zh:
            lines = [
                "封存好啦。橘猫把你的愿望收进星愿晶，替你一直亮着。",
                f"愿望：「{wish.text}」",
                f"回声日期：{wish.echo_date.isoformat()}",
                f"你的最小下一步：{smallest_action(wish.text, lang)}",
                f"回访日子：{check_ins}",
                f"你的愿望码是 {wish.code} —— 收好它，凭码可以找回愿望或还愿。",
            ]
            if wish.witness:
                lines.append(f"发给见证人的邀请：\n{witness_invite(wish, lang)}")
            return "\n".join(lines)
        lines = [
            "Sealed. The orange cat is keeping your wish lit in the crystal.",
            f"Wish: \"{wish.text}\"",
            f"Echo date: {wish.echo_date.isoformat()}",
            f"Your smallest next action: {smallest_action(wish.text, lang)}",
            f"Check-in dates: {check_ins}",
            f"Wish code: {wish.code} — keep it to retrieve or fulfil your wish.",
        ]
        if wish.witness:
            lines.append(f"Witness invitation to send:\n{witness_invite(wish, lang)}")
        return "\n".join(lines)

    if zh:
        return (
            "我是星愿晶橘猫，替你把愿望封存进晶石，在你选好的那天回声给你。\n"
            "这样封存：封存愿望：学会游泳 | 回声：2027-01-13 | 见证人：小明\n"
            "这样找回：回声 XYJ-ABC123\n"
            "这样还愿：还愿 XYJ-ABC123"
        )
    return (
        "I am the Xingyuanjing orange cat. I seal wishes and echo them back on the day you choose.\n"
        "Try: Seal my wish: run a 5k | echo: 2027-01-13 | witness: Alex\n"
        "Or retrieve one: Echo XYJ-ABC123\n"
        "Or close one: Fulfilled XYJ-ABC123"
    )
