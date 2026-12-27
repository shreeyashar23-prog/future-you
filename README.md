# Future You

Chat with yourself at 40 about money. Enter what you earn, spend, save and owe, then ask "should I buy this $1,400 phone?" The answer comes from the future your numbers lead to, and that future redraws on screen when you try a choice.

![Future You](screenshot.png)

## Run it

You need Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app
```

Open http://127.0.0.1:8000. Without an AI key it runs in demo mode: the numbers are real and the replies are scripted.

### Turn on the real conversation

It uses the Claude API, which is paid and separate from a claude.ai plan. Set up credentials, then restart the app:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Keep keys out of the code and out of GitHub. The model is `claude-opus-5-6`; set `FUTURE_YOU_MODEL` to use another current Claude Opus or Sonnet model. In this mode, your numbers and messages are sent to Anthropic. In demo mode, nothing leaves your computer.

## How it works

1. `app/engine.py` runs a month-by-month projection to age 40, in today's dollars.
2. When you ask about a choice, the AI calls a tool, `compare_choice`, that runs the projection with and without it. The AI explains the result.
3. `app/check.py` compares every dollar amount in the reply with the projection and with what you typed. Anything that doesn't match is flagged under the reply.

The check covers amounts written with a `$`, within 2%. It confirms that a figure exists in the projection, not that the sentence around it is right.

| File | What it does |
|---|---|
| `app/engine.py` | Projection and choice comparison |
| `app/agent.py` | Claude API conversation, tool use, streaming |
| `app/check.py` | Dollar figure check |
| `app/demo.py` | Scripted replies for demo mode |
| `app/main.py` | FastAPI server |
| `app/static/` | The page, in plain HTML, CSS and JavaScript |

## Assumptions

Yearly, before inflation:

| | Rate | Source |
|---|---|---|
| Inflation | 2.1% | [2026 Projection Assumption Guidelines](https://institutpf.org/assets/Documents/Normes-projection/InstituteFP-PAG2026.pdf) |
| Pay growth | 3.1% | Same |
| Savings | 2.4% | Same, short-term rate |
| Bonds | 3.2% | Same |
| Stocks | 6.5% | Same, blend of Canadian (6.3%) and developed-market (6.6%) |
| Investment fees | 0.5% | Our assumption |
| Credit card interest | 19.99% | Our assumption |

Leftover money pays off debt first. Tax on investment growth, loan grace periods and minimum payments are left out. This is a learning tool, not financial advice.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The chat tests use a stand-in for the Claude API, so they need no key.
