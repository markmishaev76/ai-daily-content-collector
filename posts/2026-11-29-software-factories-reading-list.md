---
title: "Software factories: what to read and watch first"
date: 2026-11-29
summary: A short, opinionated path through the AI-native SDLC debate, from the first manifesto to the people now arguing against it.
---

Everyone is talking about software factories, and most of the talk skips the question that matters: who checks the work when no human has read the code? I've been collecting the pieces that helped me think about that, and this is the order I'd read them in.

## Start with the idea

- [StrongDM's Software Factory](https://factory.strongdm.ai/) is the manifesto that started the current wave. A small team describes agents that write, test, and ship production software without anyone reading the code.
- [Simon Willison's explainer](https://simonwillison.net/2026/Feb/7/software-factory) is the fastest way to understand what StrongDM built and why it works for them.
- [Software Factories, Light and Dark](https://addyosmani.com/blog/software-factories/) by Addy Osmani gives the vocabulary I use most. A loop is one agent doing one job, a harness is the walls around it, and a factory is many harnessed loops feeding one review gate. A light factory keeps people reading, and a dark one doesn't.

## Then read the pushback

- [Harness Engineering is not Enough: Why Software Factories Fail](https://www.ai.engineer/talks/Ib5GBkD555M-harness-engineering-is-not-enough-why-software) by Dex Horthy argues that no amount of scaffolding fixes what the models still get wrong.
- [Built by Agents, Tested by Agents, Trusted by Whom?](https://law.stanford.edu/2026/02/08/built-by-agents-tested-by-agents-trusted-by-whom/) from Stanford CodeX asks the governance question directly.
- [Working with AI](https://www.anthropic.com/research/working-with-ai) from Anthropic's economics team is based on interviews with 58 enterprise customers, and it says what many of us see every week: once coding speeds up, review and decisions become the slow part.

## What I take from it

Generation is no longer the hard part, verification is. A factory is only as good as its checks, so I'd hand autonomy to agents exactly where the checks are cheap, fast, and trusted, and keep people in the loop everywhere else.

That is also where security comes in. The review gate has to know which agent produced a change, what that agent was allowed to do, and whether it can approve its own work. Without that, a dark factory is a pipeline that nobody can explain.

## Keep learning

- [Anthropic's engineering blog](https://www.anthropic.com/engineering) for how one lab contains its own agents, evaluates them, and rebuilt source control around them.
- [Claude Academy](https://academy.claude.com/) has a short course on building human and agent teams that is worth an hour of any engineering manager's time.
- The [Learn page](/learn/) on this site tracks the most watched recent talks, and the new "AI-Native SDLC & Software Factories" section on the front page collects what gets published each day.

If you think I've missed something that changed your mind, send it my way.
