---
title: "Thoughtworks Radar Vol 35: what I took from it for security and AI engineering"
date: 2026-12-10
summary: 117 items and 56 pages, cut down to the 26 that matter if you secure, review and ship software that agents help write.
image: static/radar35/share.png
---

The new [Thoughtworks Technology Radar](https://www.thoughtworks.com/radar) has 117 items across 56 pages, and most of the people who should read it won't find the time. I read it with one question in mind: what changes for a team that has to secure, review and ship software that agents now help write? These are my 26 picks, and what I'd do about them.

<div class="figure"><a href="/static/radar35/at-a-glance.svg"><img src="/static/radar35/at-a-glance.svg" alt="My 26 picks from the Radar, grouped by ring: Adopt, Trial, Assess and Caution"></a></div>

Source: [Thoughtworks Technology Radar, Volume 35](https://www.thoughtworks.com/radar), November 2026 ([PDF](https://www.thoughtworks.com/content/dam/thoughtworks/documents/radar/2026/11/tr_technology_radar_vol_35_en.pdf)). The picks and the grouping in the pictures are mine.

## The short version

Agents are normal now, so the interesting work has moved to two places: the environment we build around them, and the people who are supposed to check what they produce. All four of the Radar's themes point there.

| Theme | In one line |
| --- | --- |
| Harness engineering at scale | Everything around the agent (context, memory, guardrails, feedback) is becoming a discipline that needs an owner. |
| Beyond frontier models | Open-weight and small models are good enough for many tasks, so choosing a model per task is now an engineering decision. |
| Putting more agents to work | Developers run several agent sessions at once, and their attention and review capacity become the limit. |
| Constructing the AI factory | What AI costs you is decided by infrastructure: routing, serving and the platform under the models. |

## Security moved into the Adopt ring

Three security practices sit in Adopt, which is the Radar's way of saying "do this now".

**Agent sandboxing** is the default for every agent, including the ones that act in business systems and not only in a code editor. That means an isolated environment and restricted privileges, the same least privilege we give any other workload.

**Threat modeling** is described as a regular exercise led by people, with agents helping. I like how the Radar says a session should end: with explicit decisions about where unpredictable model behaviour is acceptable, and where a deterministic guardrail has to stand in front of it.

**Post-quantum cryptography** is there because data captured today can be decrypted later, which makes key exchange the first thing to migrate. The NIST standards are final, and governments are targeting 2030 to 2035.

One ring below, in Trial, is **toxic flow analysis**. It traces how untrusted text can reach a tool that acts, which is the question that matters once an agent has all three of these at the same time:

<div class="figure"><a href="/static/radar35/lethal-trifecta.svg"><img src="/static/radar35/lethal-trifecta.svg" alt="The lethal trifecta: private data, untrusted content and the ability to send data out"></a></div>

Also in Trial are stateful guardrails, which judge the whole conversation because an attack can be spread across many harmless-looking messages. MITRE ATLAS is one ring further out, in Assess, and gives a team shared names for AI threats.

## Review is the real bottleneck

The Radar says it plainly: when developers run more agents, review capacity runs out, and oversight turns into what it calls human-in-the-loop theater. A person approves diffs they can't realistically evaluate, so nobody owns the decision.

Its answer is risk-tiered human oversight, where the depth of review follows what a change could break. The tiers are the Radar's, and the examples in the picture are mine.

<div class="figure"><a href="/static/radar35/risk-tiers.svg"><img src="/static/radar35/risk-tiers.svg" alt="Risk-tiered human oversight: low-risk changes merge through CI, medium-risk changes get a human review, high-risk changes are applied by a person"></a></div>

Two warnings from the Caution ring belong in every team's working agreement. The first is the meat proxy, a person who forwards AI output to a colleague without reading it. The Radar borrows the line from KDE's draft AI guidelines: "Don't be a meat proxy." The second is treating the share of AI-written code, or the tokens you burn, as productivity. The Radar has seen developers generate busywork to hit those numbers.

Mutation testing is in Adopt for the same reason. Agents write tests that pass without checking much, and mutation testing plants small bugs to see whether any test notices.

## The harness is a product now

The instructions, skills and tools around an agent need the care we give to code, and three items say so from different angles.

Agent instruction bloat is the first. Instruction files grow until they are long, stale and contradictory, and the fix is to turn what you can into deterministic hooks and to delete what newer models no longer need. The Radar notes that Anthropic removed over 80% of Claude Code's system prompt for its latest models with no measurable loss.

Agent skill cognitive surrender is the second. Teams import large community skill libraries without reading them, and unreviewed instructions end up in the execution path, which for a security team is a supply chain problem with a new file type.

Agent Package Manager is the answer to both. It treats agent configuration as that supply chain, with lock files that record hashes and provenance, SBOM export, and a scan for hidden Unicode.

The Radar thinks the next step may be an enterprise harness: one shared layer of skills, tools, approved technologies and security policies for every team's agents.

## Six tools I'd try

| Tool | Ring | What it does |
| --- | --- | --- |
| nono.sh | Assess | Sandboxes an agent at the OS level (Landlock on Linux, Seatbelt on macOS) and blocks SSH keys by default |
| Varlock | Assess | Keeps secrets out of plain files: a schema describes the variables, and values are injected at runtime from a vault |
| Safe Chain | Assess | Wraps npm, pip and other package managers, and blocks packages published in the last 48 hours or flagged as malicious |
| zizmor | Assess | Static analysis for GitHub Actions workflows: template injection, broad permissions, actions pinned to mutable tags |
| OpenFGA | Trial | Fine-grained, relationship-based authorization modelled on Google's Zanzibar |
| Git AI | Trial | Records which lines an agent wrote, with the model and the prompt, in git notes |

## What I'd do on Monday

1. Check that every agent you run has a sandbox. The Radar stops there, and I'd add identity: each agent should have its own credentials and its own name in the audit log.
2. Sort your changes into three risk tiers, and write down who reviews which.
3. Open your agent instruction file and delete every rule a hook could enforce.

The [full Radar](https://www.thoughtworks.com/content/dam/thoughtworks/documents/radar/2026/11/tr_technology_radar_vol_35_en.pdf) is worth an hour if you have one. If you only have ten minutes, read its Caution ring.
