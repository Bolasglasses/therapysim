Practice Simulation

A practice-level management simulation about capacity, strain, and ethical tradeoffs in mental health work.

This is not a therapist simulator.
It does not model conversations, techniques, or moment-to-moment clinical decisions.

It models systems.

What This Is

This simulation represents the ecology of a mental health practice over time.

You manage:

client load

financial sustainability

professional growth

burnout

plateaus in care

deferred ethical decisions

The core tension is not “doing the right thing in a moment,”
but living with the consequences of patterns.

What This Is Not

This simulation intentionally avoids:

real-time interaction

click-timing mechanics

dialogue trees

“act now” reflex gameplay

gamified representations of therapy conversations

Those abstractions break continuity and misrepresent the work.

Sessions are treated as atomic episodes, not timelines.

Core Design Principles
1. Practice > Person

The unit of play is the practice, not the therapist’s moment-to-moment behavior.

You are managing:

throughput

strain

adaptation

erosion

tradeoffs under constraint

2. Sessions Are Atomic

A session is an episode of care, not a sequence of actions.

Each session produces outcomes:

acuity movement (or stagnation)

burnout pressure

plateau accumulation

learning (XP)

income

How those outcomes arise is abstracted.

3. Plateau Is Central

Plateau represents effort without movement.

Plateau is not failure.
It is unresolved tension.

Plateau creates decisions, not punishments.

4. Burnout Is Emergent

Burnout is not a resource to optimize directly.

It emerges from:

sustained load

unresolved plateaus

mismatches between capacity and demand

repeated short-term tradeoffs

Burnout recovers slowly and incompletely.

5. Decisions Are Deferred, Not Interruptive

The game does not interrupt play with forced choices.

Instead:

pressure accumulates

signals surface

decisions become available

the player chooses when to respond

Ignoring a decision is itself a decision.

6. No “Winning”

There is no optimal strategy.

Every choice has:

benefits

costs

delayed consequences

Stability is temporary.
Growth creates strain.
Relief creates limits.

Core Systems (High Level)
Practice State

week

cash

burnout

experience

training depth

active clients

Client State

acuity

complexity

fit

plateau

satisfaction (future churn)

Weekly Loop

Sessions resolve for active clients

Pressure accumulates (burnout, plateau)

Deferred decisions surface

Intake occurs

Recovery and attrition happen

Next week begins

Deferred Systems (Planned, Not Implemented)

These are explicitly out of scope for the current build:

client dropout

complaints / board actions

supervision

specialization paths

reputation effects

narrative summaries

They will be layered later, once the core loop is stable.

Design Constraint (Non-Negotiable)

If a mechanic requires real-time input, it does not belong in the core simulation.

Any future micro-level detail must:

be retrospective

be explanatory

never require timing or reflex

Why This Exists

This project exists to explore:

why burnout happens even when intentions are good

how ethical strain accumulates quietly

why “working harder” often worsens outcomes

how systems punish sustained care without support

It is a managerial lens on care, not a clinical one.

Status

Early refactor.
New project root.
Design-first rebuild.

Code will follow principles, not precede them.