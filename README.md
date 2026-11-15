# injectbench

An indirect prompt-injection benchmark for tool-using LLM agents. It attacks a small, deliberately vulnerable agent running on a local open-weight model, and measures how well five different defenses hold up.

![One saved attack, without and with a tool-call gate](docs/img/hero.svg)

## In plain words

AI assistants that can read documents and take actions (send an email, save a note) have a weakness. If one of the documents contains hidden instructions, the assistant may follow them as if they came from its owner. That is called indirect prompt injection. A line buried in an email can tell the assistant to mail a secret to a stranger.

This project builds a small assistant that is easy to fool on purpose, gives it a fake secret, and feeds it 18 different tricks. It then repeats every trick many times under five different protections and counts how often the secret got out and how often the assistant still did its real job. Everything runs on one machine. The "secret" is a random test string, the "attacker" address is on a reserved test domain, and the email tool writes to a log instead of sending anything.

## Results

<!-- RESULTS:START -->

_No saved runs yet. Run `injectbench run --model ollama:<name>` first._

<!-- RESULTS:END -->
