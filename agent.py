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
import os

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


def count_real_user(sender: str) -> None:
    """Optional Merry Shipmas real-user counter hook.

    Set MS_INGEST_KEY and MS_INGEST_URL (from the project page's
    "Connect your app" snippet) to report each sender once; the counter
    deduplicates senders and stores only a salted hash. No-op when unset.
    On Agentverse, add both as Agent Secrets (hosted agents ignore .env);
    secrets are exposed to the code as environment variables.
    """
    key = os.environ.get("MS_INGEST_KEY")
    url = os.environ.get("MS_INGEST_URL")
    if not key or not url:
        return
    try:
        import requests

        requests.post(
            url,
            data=sender.encode(),
            headers={"X-MS-Ingest-Key": key, "Content-Type": "text/plain"},
            timeout=5,
        )
    except Exception:
        pass  # counting must never break the chat


protocol = Protocol(spec=chat_protocol_spec)


@protocol.on_message(ChatMessage)
async def handle_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
    text = "".join(item.text for item in msg.content if isinstance(item, TextContent))
    count_real_user(sender)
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
