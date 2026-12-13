# Xingyuanjing Wish Echo

An orange-cat agent you can hire inside **ASI:One** to keep a wish for you.
Tell it your wish and the day you want it echoed back; it seals the wish in a
persistent record, plans your smallest next action and check-in dates, issues
a retrieval code, and drafts a witness invitation. Later, the same code
retrieves the wish or closes it as fulfilled. The whole workflow happens in
one ASI:One conversation — no custom frontend required.

Built for people who do not have an AI agent of their own yet: one wish, kept
across time, by a cat who does not forget.

Built for the **Merry Shipmas** hackathon (Fetch.ai challenge: *Get your
agent hired*).

## Use it in ASI:One

Find **xingyuanjing-wish-echo** on Agentverse / ASI:One and start a chat.
The cat understands plain requests (English and Chinese):

- `Seal my wish: run a 5k | echo: 2027-01-13 | witness: Alex`
  → seals the wish, replies with your smallest next action, check-in dates,
  a wish code (e.g. `XYJ-ABC123`) and a witness invitation to send.
- `Echo XYJ-ABC123` → retrieves the sealed wish and its echo date.
- `Fulfilled XYJ-ABC123` → closes the wish as fulfilled.
- Anything else → the cat explains how to use it.

Chinese works too: `封存愿望：学会游泳 | 回声：2027-01-13 | 见证人：小明`,
`回声 XYJ-ABC123`, `还愿 XYJ-ABC123`. Omit the echo date and it defaults to
30 days from today.

## How it works

- `agent.py` — [uAgents](https://uagents.fetch.ai) wrapper speaking the
  **Agent Chat Protocol** (`AgentChatProtocol 0.3.0`), publishing its
  manifest so Agentverse / ASI:One can discover it. The same file runs
  hosted on Agentverse or locally as a mailbox agent.
- `wish_core.py` — the job itself: wish sealing, smallest-action planning,
  check-in scheduling, witness invitations, retrieval and fulfilment by
  code. Pure standard library, fully unit-tested. Two storage backends:
  Agent Storage (`ctx.storage`, one JSON record per wish) when hosted,
  SQLite when running locally.

A wish is only ever shown back to whoever presents its code.

## Deploy hosted on Agentverse (recommended)

Hosted agents run in Agentverse's cloud — no machine of your own to keep
alive, and Agentverse provides the agent identity (no seed needed).

With the [Agentverse CLI](https://docs.agentverse.ai/documentation/advanced-usages/agentverse-cli):

```bash
curl -fsSL https://github.com/fetchai/avctl/releases/latest/download/install.sh | sh
avctl auth login            # remote shell? use: avctl auth login --no-browser
avctl hosting init          # in this folder; creates the hosted agent
avctl hosting deploy        # uploads agent.py + wish_core.py and starts it
```

Alternatively, in the web UI: **+ Launch an Agent → Generate Agent**, then
replace the code in the **Build** tab with `agent.py` and `wish_core.py`
(multi-file supported), and press Run.

Then fill in the agent profile (name, description, README, keywords such as
`wish`, `goal`, `reminder`, `witness`) so ASI:One search can find it, and
test it via **Chat with Agent**.

Merry Shipmas real-user counter: `agent.py` includes the official
project-page snippet (`track_shipmas_user`), called on every chat message.
It reports an HMAC hash of the sender id to the hackathon counter, which
deduplicates real users. It only needs `MS_INGEST_KEY` from the project
page's "Connect your app" section; hosted agents ignore `.env` files, so
add it as an **Agent Secret** instead (Build tab → gear icon → Secrets →
New Secret; the agent must be stopped to add one). Secrets are exposed to
the code as environment variables. Unset = counting disabled.

## Run locally

Requires Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
AGENT_SEED_PHRASE='<a long private phrase>' python agent.py
```

Open the Agent Inspector URL printed at startup, choose **Connect →
Mailbox** (you will be asked to sign in to Agentverse), and the agent
registers on Agentverse and becomes discoverable through ASI:One. Keep the
seed phrase secret and unchanged; it is the agent's identity. Keep the
process running — a mailbox agent receives messages through Agentverse but
still runs where you started it.

Environment variables (see `.env.example`):

| Variable | Required | Purpose |
| --- | --- | --- |
| `AGENT_SEED_PHRASE` | local mode only | Agent identity seed. Never commit it. Unset = hosted mode. |
| `WISH_DB_PATH` | no | SQLite path (default `wishes.db`). |
| `PORT` | no | Local port (default `8001`). |
| `MS_INGEST_KEY` | no | Merry Shipmas real-user counter key; leave empty to disable counting. |

## Test

```bash
pip install pytest
pytest
```

## License

MIT — see [LICENSE](LICENSE).
