# Prompts for your AI agent

[In italiano](agent.it.md)

Optional: the app also installs and sets itself up. Open Claude Code, Codex or another agent **in the GPU Taxi Cloud folder**, copy the prompt you need and paste it.

If the app shows an error, press **Copy for an AI agent** next to the message: the text already holds the error, the state and the last lines of the log, without your account.

## Install

```text
Install GPU Taxi Cloud from this folder

How to move
1. Read README.md and the "Map for the agent" in docs/agent.md
2. Check whether uv and the OpenSSH client are there. If something is missing, tell me what and ask me before installing it
3. Run install.ps1 on Windows, install.sh on macOS and Linux
4. Check that http://127.0.0.1:8099/api/ping answers and that on Windows the desktop icon is there
5. Guide me through the three screens of the app, one step at a time

Rules
- I sign in to Google myself: never ask me for passwords, codes or tokens
- Do not turn on Google Cloud billing or free trials
- Do not turn the GPU on: it spends my compute units

At the end tell me what you did, what you checked and what is left for me
```

## Google sign-in and project

```text
GPU Taxi Cloud stops at the sign-in or at the Colab preparation: help me get through

What I read on the screen: [write the message here]

How to move
1. Read the "Map for the agent" in docs/agent.md, then auth.py and project.py
2. Work out where we are: sign-in, permissions, Google Cloud terms, project or balance
3. Missing permissions: have me sign in again with every box ticked
4. Project just created: Google can take some minutes, so before changing anything else we wait and press Retry
5. Work or school account: the administrator may block Google Cloud, suggest trying a personal account
6. Balance at zero: a Colab plan or some units are needed, it is not an error of the app

Rules
- I use the Google pages myself: you tell me what to press
- Do not create keys, service accounts or billing
- Do not open the system keyring and do not show tokens
```

## Connect Unsloth

```text
Help me connect Unsloth to GPU Taxi Cloud

Details
- Base URL: http://127.0.0.1:8091/v1
- Model: GPU Taxi Cloud
- API key: not needed, if the field is required any text will do

How to move
1. Read http://127.0.0.1:8091/v1/models: it must answer even with the GPU off. If it does not, ask me to open GPU Taxi Cloud
2. Tell me one step at a time what to press in Unsloth: Settings, Model providers, llama.cpp, Base URL, Load available models, Add provider
3. If the connection already exists, have me open it with the pencil and check it: no duplicates
4. Have me check that GPU Taxi Cloud appears in Select model, Connected models

Rules
- Do not edit Unsloth's files or database and do not delete other providers
- "No GPU is on" in the chat is normal with the GPU off: the connection is right
- Do not turn the GPU on without asking me
```

## Pick a model

```text
Help me pick a model for GPU Taxi Cloud

I need it for: [for example coding, writing, summarizing documents]
Language: English
Compute units I have: [the number at the top of the app]

Rules
- Only public GGUF models on Hugging Face, with no approval to request
- The model plus about 1 GB must fit in the GPU memory: L4 24 GB, A100 40 GB, G4 96 GB. Leave more room for long chats
- Prefer Q4 versions or higher
- Units per hour: L4 2.73, A100 9.59, G4 about 13

Suggest two choices, a cheap one and a more powerful one
For each give repository, version, GB, suggested GPU and how many hours I get with my units
Check on Hugging Face that they really exist: if you cannot, tell me
```

## The GPU does not start

```text
In GPU Taxi Cloud the GPU does not turn on or the model does not start: find the cause

What I read on the screen: [write the message here]

How to move
1. Read the "Map for the agent" in docs/agent.md
2. Check at once whether a GPU was left on, with the "status" command of the map. If so, tell me before anything else
3. Read data/app.log and recognize the case:
   - no GPU is free: it is Google, we try later or with another GPU
   - refused: my plan does not include it
   - out of memory: a smaller model or a shorter chat is needed
   - download stuck: check that the file still exists on Hugging Face
4. Explain the cause and propose one attempt at a time

Rules
- Every start spends units: ask me first and tell me the cost per hour
- Do not change the Google project or the SSH key as a guess
```

## The connection drops

```text
GPU Taxi Cloud turns the GPU on but the connection with my computer does not open or drops

How to move
1. Read the "Map for the agent" in docs/agent.md, then data/ssh.log and data/app.log
2. Check that ssh and the key gpu_taxi_cloud_ed25519 with its .pub file exist. Do not show their content
3. See whether an antivirus, firewall, VPN or company network blocks ssh or WebSocket connections to Google
4. The simplest test is another network, for example the phone's: suggest it before touching any setting
5. If the PC was asleep, wait a minute: the app reopens the connection by itself

Rules
- Do not turn off the antivirus or the firewall: if an exception is needed, explain which one and I add it
- Do not open ports on the router and do not use tunnels of other services
- If the test takes long, remind me that the GPU is spending
```

## Slow or strange answers

```text
With GPU Taxi Cloud the answers are slow, strange or cut short

Model, GPU and chat length: [you find them in the app]
Speed shown by the app: [tokens per second]

How to move
1. Have me ask the same question in the app's Chat in the browser and in Unsloth: if only Unsloth is slow, the problem is in its settings or active tools
2. Compare the speed with the size of the model and the GPU: a model larger than the T4 memory is bound to be slow
3. Strange words or mixed languages: usually the version is too compressed, try Q4 or higher
4. Cut answers or a chat that stops: often the chat length is used up, pick a longer one and load the model again
5. Some models reason before answering: a long wait does not mean it is stuck

Change one thing at a time and tell me what improved
```

## Update or move the app

```text
Help me update GPU Taxi Cloud, or move it to another folder

How to move
1. Check that the GPU is off and ask me to close the app from the Settings
2. Make a copy of taxi_config.json and of the data folder: they hold my settings
3. Update: download the new version only from the project's GitHub page, extract it over this folder and replace the files
4. Move: move the whole folder. If step 5 fails, delete only the .venv subfolder, which is created again, and repeat it
5. Run install.ps1, or install.sh, again so the icon points to the right place too
6. Check the version in the Settings and that account and models are still there

Rules
- Ask me before deleting anything
- If I changed some files, tell me before replacing them
```

## Map for the agent

This part is for the agent, there is no need to copy it.

The whole app runs on this computer: `dashboard 8099` and `address for chats 8091`, then a local SSH tunnel on port 18092 to llama-server on the Google Colab computer. The ports can be changed in `taxi_config.json`.

| Problem | File | Check |
| --- | --- | --- |
| The app does not open | `gpu_taxi_cloud/launcher.py`, `data/app.log` | `GET http://127.0.0.1:8099/api/ping`. If another program holds a port, find which one and ask the user |
| Sign-in, permissions | `gpu_taxi_cloud/auth.py` | The sign-in lives in the system keyring: do not read it |
| Google project | `gpu_taxi_cloud/project.py` | A new project can answer 403 for some minutes |
| GPU, engine, download | `gpu_taxi_cloud/colab.py`, `data/app.log` | Lines starting with `colab:` come from Google's computer |
| Tunnel | `gpu_taxi_cloud/colab.py`, `data/ssh.log` | The app reopens the tunnel by itself: look at why it closes. `already-active-session` means the GPU is already connected to another computer: Colab accepts one connection at a time |
| Address for chats, automatic shutdown | `gpu_taxi_cloud/server.py` | `GET http://127.0.0.1:8091/v1/models` answers even with the GPU off |
| Model list | `gpu_taxi_cloud/models.py`, `gpu_taxi_cloud/folders.py` | It needs GGUF files that also exist on Hugging Face |
| Page | `gpu_taxi_cloud/web/` | After a change close and reopen the app |

Commands, from the app folder. On macOS and Linux use `.venv/bin/python`:

```sh
.venv\Scripts\python.exe taxi.py status   # read only: balance and GPUs that are on
.venv\Scripts\python.exe taxi.py stop     # turns the GPU off and verifies, ask first
.venv\Scripts\python.exe tests\test_app.py        # tests with a fake Colab, no cost
```

Good to know:

- `data/runtime.json` remembers the GPU that is on: **do not delete it**, or the app may lose it while it is billing
- `http://127.0.0.1:8099/api/status` contains the user's email and project: do not copy them into public reports
- Use only the official API already in the code: do not work around Colab's limits
- After a fix run the tests. If the problem is in the app, suggest a GitHub report with steps, version and log lines without personal data
