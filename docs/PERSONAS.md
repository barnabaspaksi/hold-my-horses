# Personas

Two kinds of persona live here:

1. **User personas**: who we build for. Every feature in the roadmap names the
   user persona(s) it serves.
2. **Coach personas**: the stable characters the app plays. They ship as job
   packs under `packs/` (see ARCHITECTURE.md, "Job packs").

## User personas

### U1. Mira, the many-hats developer (primary)
- Full-stack dev in a 30-person company; also does DevOps, some data work, and
  talks to customers.
- Pain: does not know what she does not know. Learns by searching under deadline.
- Wants: "Given what I am doing this week, what one concept should I learn, and
  where in my own code does it matter?"
- Features: context ingestion (E3), next-concept suggestions (E2), voice nudges
  while coding (E5).

### U2. Tomas, the career switcher / junior
- Six months into his first dev job, came from another field.
- Pain: too shy to ask seniors basic questions repeatedly; no structured path.
- Wants: a patient coach, a learning plan, and visible progress.
- Features: goal setting and check-ins (E2), explanations grounded in team docs
  (E3), progress view (E4).

### U3. Ana, the senior generalist leveling up for AI
- 15 years of experience; now the bottleneck is imagining what to build with AI.
- Pain: no time for courses; needs sparring, not tutorials.
- Wants: a critical sparring partner that reads her design docs and challenges
  them.
- Features: sparring coach persona (E6), document review mode (E3), voice
  conversations (E5).

### U4. Sam, the maintainer
- The one engineer who runs the coach in house, with AI help.
- Pain: limited time; must keep data in house; must swap providers when prices
  or policies change.
- Wants: one config file, plug-ins with tiny interfaces, clear docs, tests.
- Features: plugin registry (E0), provider adapters (E1, E5), self-hosting (E9).

### U5. Lea, the team lead / L&D owner (later)
- Wants to see who struggles and who thrives, to help early.
- Constraint: only with consent and aggregated; never raw conversations.
- Features: org insights (E8), goal templates per job pack (E6).

## Coach personas (initial set)

| Id | Name | Style | Good for |
|---|---|---|---|
| `generalist-dev` | **Coach Ren** | Calm, Socratic, short answers, always ends with one next step. Default until another coach is chosen. | U1, U2 |
| `software-coach` | **Software coach** | Reads the same work through software craft: code, tests, and design. | U1, U2 |
| `business-coach` | **Business coach** | Reads the same work through outcomes, priorities, and trade-offs. | U1, U2, U3 |
| `philosopher` | **Philosopher** | Reads the same work through the question behind the task, assumptions, and what is worth doing. | U1, U3 |
| `sparring` *(planned)* | **Vik** | Direct, challenges assumptions, asks "what would break this?" | U3 |
| `onboarding` | **Juno** | Warm, structured, builds a 30/60/90-day plan. Answers company questions from the documents and names the source. | U2 |

A coach persona = name + voice/style prompt + focus areas + goal templates +
optional avatar and voice choice. Adding one is adding a folder under `packs/`.
The sidebar picks the coach. The choice is stored in the local database and
used by later replies, the work plan, and the goal map. Vik stays
planned until the pack exists.
