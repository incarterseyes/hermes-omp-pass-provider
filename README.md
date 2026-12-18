![omp pass for Hermes — a pixel-art winged π over a glowing horizon](assets/banner.png)

# OMP Pass for Hermes Agent

Use your [OMP Pass](https://pass.omp.sh/) subscription in [Hermes Agent](https://github.com/NousResearch/hermes-agent). Choose Gemini, DeepSeek, Claude or GPT from `/model`, stream replies, run Hermes tools and check plan limits with `/usage`. No OMP CLI or local proxy is required.

**Community beta · v0.1.0 · Hermes 1.0.6+ · [MIT](LICENSE) · [Changelog](CHANGELOG.md)**

An unofficial plugin. This project is independent of Nous Research, Stencil Labs and the OMP project.

## Install

With [Hermes Agent](https://hermes-agent.nousresearch.com/docs/getting-started/installation) 1.0.6 or later installed, run the following command.

```sh
hermes plugins install incarterseyes/hermes-omp-pass-provider --enable
```

Hermes will identify this repository as an unreviewed custom source. You can [inspect the provider](__init__.py) before installing. Use `hermes plugins update omp-pass` to update a Git installation.

<details>
<summary>Install from a ZIP or local checkout</summary>

From the extracted project directory on macOS or Linux, run the following command.

```sh
make install
```

This copies only the provider and its manifest into the current Hermes home. Run it again to update. To target a specific profile, set `HERMES_HOME` to that profile's directory first. Choose one installation method per profile.

For a local install without Make, run these commands from the project directory.

```sh
dest="${HERMES_HOME:-$HOME/.hermes}/plugins/model-providers/omp-pass"
mkdir -p "$dest"
cp __init__.py plugin.yaml "$dest/"
```

</details>

## Connect your account

**Personal API key (recommended).** Get a personal `sk-omp-…` inference key from [Stencil Cloud](https://cloud.stencil.so/). Run the command below and paste the key into the masked prompt. Keep the key out of shell history and project files.

```sh
hermes auth add omp-pass --type api-key
```

**Browser sign-in (experimental).** This alternative uses [OMP's public OAuth client ID](https://github.com/can1357/oh-my-pi/blob/main/packages/catalog/src/compat/rules/auth/stencil.kdl). Stencil's authorization for third-party use of that ID is unconfirmed. Use the personal key option to avoid this dependency.

```sh
hermes auth add omp-pass
```

Choose the account that holds your subscription. Hermes handles the browser callback on a temporary local port, stores the grant in the active profile and refreshes it when needed.

## Send a first message

```sh
hermes auth status omp-pass
hermes -z "Reply with OK" --provider omp-pass -m google/gemini-4-neon
```

The second command uses a small amount of your subscription allowance. To make OMP Pass your everyday provider, run `hermes model`, choose **OMP Pass**, then select a model. Keep the API mode unset so Hermes can choose the right protocol when you switch models.

| In Hermes | What it does |
| --- | --- |
| `/model` | Choose from the current Stencil Cloud catalog |
| `/usage` | Show five-hour and weekly usage, including reset times when available |

Keep the vendor prefix when you specify a model on the command line. For example, try `deepseek/deepseek-v4.1-flash`, `anthropic/claude-haiku-5-5` or `openai/gpt-6-luna`. Availability depends on the account. If discovery fails, the picker can show bundled entries that are unavailable on your plan.

## Manage credentials

- `hermes auth list omp-pass` shows saved credentials. If you added more than one, use `hermes auth remove omp-pass 1` to remove the first entry after checking its label.
- `hermes auth refresh omp-pass` renews a browser login. Personal keys are managed in Stencil Cloud.
- `hermes auth logout omp-pass` removes **all** saved OMP Pass credentials in the active profile. Revoke personal keys separately in Stencil Cloud.

To uninstall, switch providers and log out first. For GitHub installs, run `hermes plugins uninstall omp-pass`. For local installs, delete `__init__.py` and `plugin.yaml` from `$HERMES_HOME/plugins/model-providers/omp-pass/` (default `~/.hermes/plugins/model-providers/omp-pass/`). Start a fresh Hermes session.

## Privacy and compatibility

Hermes stores credentials in its profile credential pool. Browser login uses `auth.stencil.so`. The plugin fetches models and plan usage from `cloud.stencil.so`. Hermes sends inference requests to that host, including conversation context, enabled tool definitions, tool results and any supplied images. Auxiliary tasks such as summarization default to DeepSeek Flash. The plugin adds no telemetry or separate credential store.

- This beta requires in-process provider loading. Hermes's isolated plugin host cannot pass the live SDK client used for auxiliary requests.
- OpenAI models use Responses. Gemini, DeepSeek and Claude use Chat Completions. Hermes's Messages adapter strips the `anthropic/` prefix required by Stencil, so the plugin uses Stencil's compatible chat endpoint for Claude.
- The plugin covers model inference. OMP-specific features such as Spotlight ranking and Jev judging are outside its scope.

## Development

With Python 3.14 and Hermes's core dependencies available, run these commands in a clean checkout.

```sh
python -B -m unittest discover -s tests -v
hermes plugins validate .
```

The tests use a temporary Hermes home and simulated credentials. The [Hermes provider guide](https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/developer-guide/model-provider-plugin.md) and [OMP provider reference](https://github.com/can1357/oh-my-pi/blob/main/docs/providers.md) describe the underlying interfaces.

The [banner and social preview generator](assets/banner.py) draws both images from code using Pillow and Geist. Its header includes the build commands. These tools are only needed to regenerate the artwork.
