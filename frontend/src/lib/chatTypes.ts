/**
 * Types of the built-in research chat and reports (M4). Owner: chat.
 *
 * Mirrors the backend's `sqa_papers.chat` (engine.py docstring = the SSE
 * protocol, store.py = the persisted rows, sources.py = the registry entry).
 */

export type Verdict = "supported" | "partial" | "unsupported";
export type StepStatus = "active" | "done" | "error";
export type TurnStatus = "running" | "done" | "cancelled" | "error" | "waiting";

/** One entry of the chat's citation registry: a stable number for an item address. */
export interface ChatSource {
    no: number;
    /** `<paper ref>#<item key>` */
    address: string;
    paper_id: string | null;
    ref: string | null;
    title: string | null;
    key: string | null;
    kind: string | null;
    label: string | null;
    page: number | null;
    quote: string;
    locator: { page: number; rects?: number[][] } | null;
    matches: string[];
}

export interface ToolStep {
    kind: "tool";
    id: string;
    name: string;
    args?: Record<string, unknown>;
    status: StepStatus;
    summary?: string;
    subagent?: number | null;
}

export interface SubagentStep {
    kind: "subagent";
    index: number;
    task?: string;
    status: StepStatus;
    summary?: string;
}

export interface AskQuestion {
    id: string;
    question: string;
    options?: string[];
    multi?: boolean;
}

export interface AskStep {
    kind: "ask_user";
    id: string;
    question: string;
    options?: string[];
    questions?: AskQuestion[];
}

export interface ReportStep {
    kind: "report";
    id: string;
    title: string;
}

export type Step = ToolStep | SubagentStep | AskStep | ReportStep;

/** A citing sentence of the answer and the check's judgement of it. */
export interface Claim {
    id: number;
    sentence: string;
    nos: number[];
    sources?: { no: number; label: string; text: string }[];
    verdict: Verdict | null;
    reason?: string;
    missing_numbers?: string[];
}

export interface Verification {
    status: "active" | "done";
    count?: number;
    claims?: Claim[];
}

/** An edit the agent proposed in this turn (live `suggestion` event; the review margin decides it). */
export interface TurnSuggestion {
    id: string;
    path: string;
    status: string;
}

/** One question + answer of a chat, as the server stores it and the UI draws it. */
export interface Turn {
    id: string;
    seq?: number;
    user_text: string;
    answer: string;
    reasoning: string;
    steps: Step[];
    verification: Verification | null;
    status: TurnStatus;
    error?: string | null;
    created_at?: string;
    /** Suggestions announced while the turn streamed (stored turns derive them from `propose_edit` steps). */
    suggestions?: TurnSuggestion[];
}

export interface Chat {
    id: string;
    owner_id: string;
    title: string;
    project_id: string;
    /** Empty = all of the project's papers. */
    paper_ids: string[];
    lang?: string;
    model?: string | null;
    shared?: boolean;
    created_at: string;
    updated_at: string;
}

export interface ChatDetail extends Chat {
    turns: Turn[];
    sources: ChatSource[];
    pending?: Omit<AskStep, "kind"> | null;
    /** A turn is still running on the server (e.g. after a reload). */
    running?: boolean;
}

export interface Report {
    id: string;
    owner_id: string;
    owner_name?: string;
    chat_id: string | null;
    project_id: string;
    title: string;
    markdown: string;
    sources: ChatSource[];
    shared_with: string[];
    shared_all: boolean;
    created_at: string;
    updated_at: string;
}

/** The SSE events of one turn (`data: {"type": …}`), ended by `data: [DONE]`. */
export type ChatEvent =
    | { type: "session"; chat_id: string; turn_id: string }
    | { type: "text"; delta: string }
    | { type: "reasoning"; delta: string }
    | { type: "discard" }
    | ({ type: "tool" } & Omit<ToolStep, "kind">)
    | ({ type: "subagent" } & Omit<SubagentStep, "kind">)
    | { type: "sources"; sources: ChatSource[] }
    | ({ type: "ask_user" } & Omit<AskStep, "kind">)
    | { type: "report"; id: string; title: string }
    | ({ type: "verify" } & Verification)
    | { type: "answer_patch"; text: string }
    | { type: "done"; turn_id: string; status: TurnStatus; answer: string }
    | { type: "error"; detail: string }
    | ({ type: "suggestion"; turn_id?: string | null } & TurnSuggestion);
