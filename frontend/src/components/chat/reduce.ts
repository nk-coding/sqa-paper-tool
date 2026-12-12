/**
 * The live turn as a pure fold over its SSE events (backend `chat/engine.py`).
 * Owner: chat. `reduceTurn` never mutates its input; what an event means for
 * the chat as a whole (its id, its citation registry) is returned as an effect.
 */
import type { ChatEvent, ChatSource, Step, StepStatus, Turn } from "@/lib/chatTypes";

export type TurnEffect =
    | { type: "session"; chatId: string; turnId: string }
    | { type: "sources"; sources: ChatSource[] }
    | { type: "report"; id: string; title: string };

export interface TurnUpdate {
    turn: Turn;
    effect?: TurnEffect;
}

/** A fresh turn for the question just sent, waiting for its first event. */
export function liveTurn(userText: string, id = "live"): Turn {
    return { id, user_text: userText, answer: "", reasoning: "", steps: [], verification: null, status: "running" };
}

/** A settled step never goes back to `active` (an out-of-order event). */
function nextStatus(prev: StepStatus, ev: StepStatus): StepStatus {
    return ev === "active" && prev !== "active" ? prev : ev;
}

function upsert<S extends Step>(steps: Step[], match: (s: Step) => boolean, make: () => S, merge: (s: S) => S): Step[] {
    const i = steps.findIndex(match);
    if (i < 0) return [...steps, make()];
    const next = steps.slice();
    next[i] = merge(steps[i] as S);
    return next;
}

/** Close the steps still running when a turn ends early. */
export function settleActive(steps: Step[], to: StepStatus = "error"): Step[] {
    return steps.map((s) => ((s.kind === "tool" || s.kind === "subagent") && s.status === "active" ? { ...s, status: to } : s));
}

function reduceStep(turn: Turn, ev: ChatEvent): Turn {
    if (ev.type === "tool") {
        const { type: _t, ...rest } = ev;
        const steps = upsert(
            turn.steps,
            (s) => s.kind === "tool" && s.id === ev.id && (s.subagent ?? null) === (ev.subagent ?? null),
            () => ({ kind: "tool" as const, ...rest }),
            (s) => ({ ...s, ...rest, args: ev.args ?? s.args, status: nextStatus(s.status, ev.status) }),
        );
        return { ...turn, steps };
    }
    if (ev.type === "subagent") {
        const { type: _t, ...rest } = ev;
        const steps = upsert(
            turn.steps,
            (s) => s.kind === "subagent" && s.index === ev.index,
            () => ({ kind: "subagent" as const, ...rest }),
            (s) => ({ ...s, ...rest, task: ev.task || s.task, status: nextStatus(s.status, ev.status) }),
        );
        return { ...turn, steps };
    }
    if (ev.type === "ask_user") {
        const { type: _t, ...rest } = ev;
        const steps = turn.steps.filter((s) => !(s.kind === "ask_user" && s.id === ev.id));
        return { ...turn, status: "waiting", steps: [...steps, { kind: "ask_user", ...rest }] };
    }
    return turn;
}

/** Apply one event. Unknown events leave the turn as it is. */
export function reduceTurn(turn: Turn, ev: ChatEvent): TurnUpdate {
    switch (ev.type) {
        case "session":
            return { turn: { ...turn, id: ev.turn_id }, effect: { type: "session", chatId: ev.chat_id, turnId: ev.turn_id } };
        case "text":
            return { turn: { ...turn, answer: turn.answer + (ev.delta ?? "") } };
        case "reasoning":
            return { turn: { ...turn, reasoning: turn.reasoning + (ev.delta ?? "") } };
        case "discard":
            return { turn: { ...turn, answer: "" } };
        case "tool":
        case "subagent":
        case "ask_user":
            return { turn: reduceStep(turn, ev) };
        case "sources":
            return { turn, effect: { type: "sources", sources: ev.sources ?? [] } };
        case "report":
            return {
                turn: { ...turn, steps: [...turn.steps, { kind: "report", id: ev.id, title: ev.title }] },
                effect: { type: "report", id: ev.id, title: ev.title },
            };
        case "verify": {
            const { type: _t, ...v } = ev;
            return { turn: { ...turn, verification: { ...(turn.verification ?? {}), ...v } } };
        }
        case "answer_patch":
            return { turn: { ...turn, answer: ev.text } };
        case "done":
            return {
                turn: {
                    ...turn,
                    id: ev.turn_id || turn.id,
                    answer: ev.answer ?? turn.answer,
                    status: turn.status === "error" ? "error" : ev.status,
                    steps: settleActive(turn.steps, "done"),
                },
            };
        case "error":
            return { turn: { ...turn, status: "error", error: ev.detail, steps: settleActive(turn.steps) } };
        case "suggestion": {
            const rest = (turn.suggestions ?? []).filter((s) => s.id !== ev.id);
            return { turn: { ...turn, suggestions: [...rest, { id: ev.id, path: ev.path, status: ev.status }] } };
        }
        default:
            return { turn };
    }
}

/** Fold a whole event sequence (tests, replays). */
export function replayTurn(events: ChatEvent[], start: Turn = liveTurn("")): { turn: Turn; effects: TurnEffect[] } {
    let turn = start;
    const effects: TurnEffect[] = [];
    for (const ev of events) {
        const up = reduceTurn(turn, ev);
        turn = up.turn;
        if (up.effect) effects.push(up.effect);
    }
    return { turn, effects };
}

/** Citation number → verdict of the check (the worst verdict among the claims citing it). */
export function verdictsByNo(turn: Pick<Turn, "verification">): Map<number, "supported" | "partial" | "unsupported"> {
    const rank = { supported: 0, partial: 1, unsupported: 2 } as const;
    const out = new Map<number, "supported" | "partial" | "unsupported">();
    for (const c of turn.verification?.claims ?? []) {
        if (!c.verdict) continue;
        const nos = c.nos?.length ? c.nos : (c.sources ?? []).map((s) => s.no);
        for (const n of nos) {
            const prev = out.get(n);
            if (!prev || rank[c.verdict] > rank[prev]) out.set(n, c.verdict);
        }
    }
    return out;
}

/** The open question of the chat, if its last turn ends with one. */
export function pendingAsk(turns: readonly Turn[]) {
    const last = turns[turns.length - 1];
    if (!last || last.status !== "waiting") return null;
    for (let i = last.steps.length - 1; i >= 0; i--) {
        const s = last.steps[i];
        if (s.kind === "ask_user") return s;
    }
    return null;
}
