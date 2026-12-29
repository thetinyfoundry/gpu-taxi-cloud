# Use GPU Taxi Cloud in Unsloth

[In italiano](unsloth.it.md)

## Connect it once

You can do this with the GPU off. GPU Taxi Cloud must be open.

1. In Unsloth open **Settings**, then **Model providers**
2. In **Search providers** type **llama.cpp** and open it
3. Paste `http://127.0.0.1:8091/v1` into **Base URL**. If an API key is required, type anything
4. Press **Load available models** and tick **GPU Taxi Cloud**
5. Press **Add provider**

The grey text `http://localhost:9931/v1` inside **Base URL** is only an example: the field is empty until you paste the address.

To fix a connection you already have, open it with the pencil, paste the address, check that the model is `GPU Taxi Cloud` and press **Save provider**.

## Every time

1. In GPU Taxi Cloud choose the model and the GPU, then press **Turn on the GPU**. The first load can take a few minutes, because Colab downloads the model
2. In an Unsloth chat open **Select model**, then **Connected models**, and pick **GPU Taxi Cloud**
3. When you are done press **Turn off the GPU**

The name in Unsloth stays the same when you change model or GPU: there is nothing to set up again.

## If something does not work

| What you see | What to do |
| --- | --- |
| **Base URL is required for this provider** | The **Base URL** field is empty: paste `http://127.0.0.1:8091/v1` |
| **Load available models** finds nothing | Check that GPU Taxi Cloud is open and that the address ends in `/v1` |
| "No GPU is on" in the chat | Turn the GPU on in GPU Taxi Cloud and wait until the taxi reaches your computer |
| Long chats get cut | Choose a longer chat length in GPU Taxi Cloud, then load the model again |
| Strange words or mixed languages | The model is compressed too much: choose a version with Q4 or higher in its name |
| Slower in Unsloth than in the browser chat | Unsloth can send extra settings and tools with each request: turn off the ones you do not need and compare |

## Your models

GPU Taxi Cloud finds the GGUF models downloaded with Unsloth, Hugging Face and LM Studio by itself, even if you changed the folder in Unsloth's settings. For another folder: **Change**, **Yours**, **Folders checked**.

Nothing is uploaded from your computer: the app reads only the names, then Colab downloads the same file from Hugging Face. So a model that exists only on your computer, or in a private repository, cannot be used.

Every time you turn a GPU on, Google assigns a new, empty computer and the model is downloaded again. While the GPU stays on there is nothing more to wait for.

Unsloth's own guide: [Connections](https://unsloth.ai/docs/integrations/connections).
