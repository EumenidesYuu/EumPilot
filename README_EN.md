![OfficePilot](docs/cover.svg)

# OfficePilot

[中文](README.md) · [Architecture](docs/architecture.md) · [Screenshot](docs/creative.png)

A local commerce workspace that connects business questions, review workflows and product marketing. The interface and sample questions are in Chinese.

![Local poster generation with sample data](docs/demo.gif)

## Offline evaluation

All 16 fixed question scenarios passed. The median across 48 in-process requests was 23.7 ms, including 15 expected validation errors. This measures local rules and SQLite. No external model was used. [Raw results](docs/benchmark.json) · [Methodology and approval sequence](docs/evaluation.md)

Run **python scripts/evaluate.py** to reproduce the benchmark. Run **python scripts/check.py --replay** to inspect a simulated approval, return, resubmission and concurrent acceptance.

## Try it on Windows

Install Python 3.12 and Node.js 22 with npm. Run **start.cmd** from an extracted copy. The first build requires internet access. Use the automatically opened browser tab to create the first administrator. Keep the setup URL private. Local state lives under data/ and the default port is 18721.

Open 营销创意中心, select the simulated stores, a seven-day window and OP0014. Choose local production and uncheck video. The sample uses a labeled illustration, templates and Pillow. Inspect the size reminder, review checks and execution trace. A high refund share prompts a reminder but cannot establish why buyers returned an item.

## Implementation

Vue 3 and TypeScript power the dashboard. The operational workbench uses plain JavaScript. FastAPI serves both. A LangGraph workflow handles copy generation, review and bounded revision. The local workspace uses SQLite. External providers are optional, may receive submitted content and may incur fees. No model weights or credentials are bundled.

From an activated virtual environment after building the frontend, install pytest and run **python scripts/check.py** followed by **python scripts/smoke.py**. The Windows release candidate passed 44 regression tests and a startup check. Provider mocks do not measure model quality. The optional Docker/MySQL configuration and GPU inference were not verified. Keep this demo on loopback and use synthetic data only.
