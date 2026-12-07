# Assistant setting

One switch decides whether the product has any part that uses a language model.

## What it does

- **On** (the setting the product has always had): the live app may show the Ask chat, but only
  when the server has a model key. Without a key the page shows the fixed-rule question box.
- **Off**: the product has no model-backed part at all.
  - The server does not add the assistant's addresses (`/api/v1/ask`, `/api/v1/ask/status`, and
    any later model-backed address added through the same `register` call). A request to one
    gets the plain 404 every unknown address gets.
  - The web build never asks for the assistant and never shows the chat, its "AI" badge or the
    "Use the AI assistant" button.
  - The fixed-rule question box stays. It is a lookup table plus the engine's own records, not a
    model.

The estimate never uses a model, whatever the setting: the engine, the reforms, a run, a
comparison and every export import nothing from the assistant and open no network connection
(`tests/test_estimate_has_no_ai.py`).

## How to set it

First match wins:

1. The environment variable `VISIONHOUSING_ASSISTANT=off` (or `on`). Use it for one server start
   or one build.
2. The key `assistant: "off"` (or `"on"`) in `assumptions/static_site.yaml`.
3. Neither: on.

Examples:

```sh
VISIONHOUSING_ASSISTANT=off visionhousing serve            # server with no assistant address
cd web && VISIONHOUSING_ASSISTANT=off npm run build:static # static site with no chat
```

The hosted site has two more switches, both inside "on": `hosted_ask:` in
`assumptions/static_site.yaml` (or `VISIONHOUSING_HOSTED_ASK`) decides whether the static build
asks the site's `/api/ask` function at all, and `ASK_LIVE=off` in the host's environment turns
that function off without a new build. With the assistant off, neither matters: the static build
never asks. See [the hosted site](ask.md#the-hosted-site-apiask).

`1`/`0`, `yes`/`no` and `true`/`false` also work. Any other word stops the server or the build
with a plain error, so a typo never leaves the assistant on by mistake.

## Where it lives

| Part | File | What it reads |
| --- | --- | --- |
| Server | `src/visionhousing/ask/switch.py`, checked at the top of `register` in `src/visionhousing/ask/routes.py` | the variable, then the file |
| Web build | `web/vite.config.js` (`assistantSetting`) sets `VITE_ASSISTANT` | the same two places |
| Hosted function | `api/ask.py`, `src/visionhousing/ask/hosted.py` | the variable, then the file, then `ASK_LIVE` |
| Web build (hosted) | `web/vite.config.js` (`hostedAskSetting`) sets `VITE_ASK_HOSTED` for a static build with the assistant on | `VISIONHOUSING_HOSTED_ASK`, then `hosted_ask:` |
| Page | `web/js/lib/api.js` (`ASSISTANT_OFF`), `web/js/ui/ask-chat.js` (`useAssistantOn`) | `VITE_ASSISTANT` |

## Fingerprints

None move. `switch.py` sits in the `ask` package, which is left out of the code fingerprint, and
`static_site.yaml` is a words file, outside the assumptions fingerprint. Turning the setting on
or off never changes a run id, a cached result or an export.

## Tests

- `tests/test_assistant_setting.py`: how the setting is read; the server's address table with it
  on and off; the page code's gates; the web build reads the setting the same way as the server.
- `tests/test_estimate_has_no_ai.py`: the estimate path's import graph, a Testland run with the
  network blocked, and the run, compare and export addresses with the model client set to fail.
