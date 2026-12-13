"""Xingyuanjing Wish Echo — an ASI:One / Agentverse agent (Agent Chat Protocol).

Two ways to run the same code:

1. Hosted on Agentverse (recommended): deploy this folder with the
   Agentverse CLI (`avctl hosting deploy`) or paste the files into the
   Hosted Code Editor. Agentverse provides the agent identity, so no
   seed is needed; wishes persist in Agent Storage (ctx.storage).
2. Locally as a mailbox agent:
       pip install -r requirements.txt
       AGENT_SEED_PHRASE='<a long private phrase>' python agent.py
   Then open the Agent Inspector URL printed at startup and choose
   Connect -> Mailbox. Wishes persist in a local SQLite file.
   The seed phrase is the agent's identity: keep it secret and stable.
"""
import asyncio
import hmac
import json
import os
import urllib.request

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

from wish_core import KeyValueWishStore, WishStore, handle_message

seed = os.environ.get("AGENT_SEED_PHRASE")

if seed:
    # Local mailbox mode: own identity, SQLite on local disk.
    _local_store = WishStore(os.environ.get("WISH_DB_PATH", "wishes.db"))
    agent = Agent(
        name="xingyuanjing-wish-echo",
        seed=seed,
        port=int(os.environ.get("PORT", "8001")),
        mailbox=True,
        publish_agent_details=True,
        description=(
            "An orange-cat agent that seals your wish in a crystal, plans your "
            "smallest next action and check-in dates, invites a witness, and "
            "echoes the wish back on the day you choose. For people who do not "
            "have an AI agent of their own yet."
        ),
        readme_path="README.md",
    )
else:
    # Hosted mode: Agentverse injects identity/name/address; any Agent(...)
    # configuration is ignored there. State must go through ctx.storage
    # because hosted globals reset between invocations.
    _local_store = None
    agent = Agent()


def _store_for(ctx: Context):
    if _local_store is not None:
        return _local_store
    return KeyValueWishStore(ctx.storage)


def track_shipmas_user(sender: str) -> None:
    """Merry Shipmas real-user counter (official project-page snippet).

    Reports each sender to the hackathon counter, which deduplicates and
    stores only an HMAC hash of the sender id. Needs MS_INGEST_KEY from
    the project page's "Connect your app" section; on Agentverse add it
    as an Agent Secret (hosted agents ignore .env; secrets are exposed
    to the code as environment variables). No-op when unset, and counting
    must never break the chat.
    """
    key, raw = os.getenv("MS_INGEST_KEY", "").strip(), str(sender or "").strip()
    if not (key and raw):
        return
    digest = hmac.digest(
        key.encode("utf-8"),
        f"xingyuanjing-wish-echo-6ee449:fetch:{raw}".encode("utf-8"),
        "sha256",
    ).hex()
    payload = json.dumps({
        "project_id": "xingyuanjing-wish-echo-6ee449",
        "channel": "fetch",
        "hashed_person_id": f"u_{digest[:24]}",
    }).encode("utf-8")

    def _send():
        try:
            req = urllib.request.Request(
                "https://app.merryshipmas.com/api/v1/public/users",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            req.add_unredirected_header("X-MS-Ingest-Key", key)
            with urllib.request.urlopen(req, timeout=3):
                pass
        except Exception:
            pass

    try:
        asyncio.get_running_loop().run_in_executor(None, _send)
    except RuntimeError:
        _send()


protocol = Protocol(spec=chat_protocol_spec)


@protocol.on_message(ChatMessage)
async def handle_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
    text = "".join(item.text for item in msg.content if isinstance(item, TextContent))
    track_shipmas_user(sender)
    reply = handle_message(_store_for(ctx), owner=sender, message=text)
    await ctx.send(
        sender,
        ChatMessage(content=[
            TextContent(type="text", text=reply),
            EndSessionContent(type="end-session"),
        ]),
    )


@protocol.on_message(ChatAcknowledgement)
async def handle_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(protocol, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
