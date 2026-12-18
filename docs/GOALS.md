# Goals

> Single source of truth for *why* this project exists. Agents: read this before
> proposing features. If a task does not serve a goal below, flag it instead of
> building it.

## Elevator pitch (30 seconds)

Coaching used to be a perk for executives because a good coach is expensive.
Most people in a company never get one, even though the payoff is huge.

**Hold my horses** is a personal AI coach that a company runs in house. It reads
what you actually work on (docs, code, notes, conversations), remembers your
goals, and talks to you like a coach who has been watching over your shoulder:
short, timely, specific advice, by text or by voice.

Because everything stays on the company's own infrastructure, the data never
leaves. Because it is plain open code with plug-in providers, one maintainer
plus AI can keep extending it. It is not a SaaS product to sell; it is a recipe
any company can copy to upskill its workforce at a cost that was never possible
before.

## The pitch in one line

*A coach for everyone who wears many hats: it knows your work, remembers your
goals, and tells you the next thing worth learning.*

## The problem

1. **Coaching is neglected** in companies, despite enormous value, because it was
   expensive and did not scale.
2. **Knowing what to learn next is hard.** For generalists, the next concept to
   understand is not obvious. Finding it alone is slow; asking seniors is costly.
3. **The human is the bottleneck.** AI builds things easily now; imagining what
   to build next requires people to level up continuously.
4. **The junior pipeline is at risk.** Demographics and hiring trends mean fewer
   qualified juniors. New people must learn faster and experienced ones must
   keep improving.

## Why an AI coach can beat a generic assistant

- **Context:** it reads the person's working assets, so advice is specific.
- **Persistence:** a stable coach persona plus long-lived goals and memory.
- **Timing:** low-delay, context-relevant nudges (the "voice coach in a chess app"
  effect: generic voice, but immediate and relevant, feels personal).
- **Measurement:** goals and interactions are digital, so progress can be seen
  over time, by the person first and, with consent, by the organization.

## Target users

Coders and generalists who wear many hats, where the next skill is not
immediately clear. Not narrow specialists. See [PERSONAS.md](PERSONAS.md).

## Principles

1. **In house first.** Self-hostable; no data must leave unless the operator
   picks a cloud provider. Local providers are always an option.
2. **Plug and play.** Jobs/roles, LLM providers, voice providers, context sources
   and visual assets are plug-ins behind small interfaces. See
   [ARCHITECTURE.md](ARCHITECTURE.md).
3. **Small first.** One user, one machine, SQLite, no auth complexity. Scale later
   only when a real need shows up.
4. **Maintainable by one person plus AI.** Boring stack, small modules, tests,
   and docs that agents can follow ([AGENTS.md](../AGENTS.md)).
5. **The person owns their coaching.** Organization-level insight is opt-in,
   aggregated, and comes late (Epic E8).
6. **Not a product race.** No USP hunting, no marketing features. Copyable.

## Non-goals (for now)

- Multi-tenant SaaS, billing, or user management at scale.
- Replacing managers or performance reviews.
- Building our own models.

## Success measures

| Stage | Signal |
|---|---|
| MVP (single user) | The builder uses the coach weekly for a month and keeps at least one goal active. |
| MVP | The builder comes back on a second day in the week, and the coach still knows the goal. |
| MVP | A coaching reply uses the person's own work to shape the advice, and names a file only when an example helps. |
| MVP | The conversation stays in the chat: the coach collects a decision, and a file is named only as an example. |
| Pilot (5 to 10 people) | Each person can name one thing they learned faster because of the coach. |
| Pilot | A new job pack or provider is added by one person in under a day. |
| Later | Goal progress over time is visible per person and, opt-in, per team. |
