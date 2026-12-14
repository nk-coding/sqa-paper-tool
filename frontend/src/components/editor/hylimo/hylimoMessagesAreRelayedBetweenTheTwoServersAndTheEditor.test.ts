import { describe, expect, it } from "vitest";
import { HylimoLanguageServer, type MessagePort } from "./languageServer";

/**
 * The page sits between HyLiMo's two servers and the editor (`languageServer.ts`): notifications
 * wait for `initialize` and keep their order, `remote/*` messages cross between the servers, a
 * graphical edit (`workspace/applyEdit`) reaches the editor of its document, and our own requests
 * are told apart from the servers' by their string ids.
 */
type Msg = { jsonrpc: "2.0"; id?: number | string; method?: string; params?: unknown; result?: unknown };

class FakePort implements MessagePort {
    sent: Msg[] = [];
    private listener: ((e: { data: Msg }) => void) | null = null;
    postMessage(message: unknown): void {
        this.sent.push(message as Msg);
    }
    addEventListener(_: "message", listener: (e: { data: Msg }) => void): void {
        this.listener = listener;
    }
    terminate(): void {}
    receive(data: Msg): void {
        this.listener!({ data });
    }
}

function setup() {
    const ports: FakePort[] = [];
    const server = new HylimoLanguageServer(() => {
        const p = new FakePort();
        ports.push(p);
        return p;
    });
    const [primary, secondary] = ports;
    return { server, primary, secondary };
}

async function initialize(primary: FakePort): Promise<void> {
    const init = primary.sent.find((m) => m.method === "initialize")!;
    primary.receive({ jsonrpc: "2.0", id: init.id, result: { capabilities: {} } });
    await Promise.resolve();
    await Promise.resolve();
}

const tick = () => new Promise((r) => setTimeout(r, 0));

describe("HyLiMo message routing", () => {
    it("makes the second worker the layout server and holds notifications until initialize is answered", async () => {
        const { server, primary, secondary } = setup();
        expect(secondary.sent[0]).toMatchObject({ method: "remote/setId", params: 1 });
        server.notify("textDocument/didOpen", { n: 1 });
        server.notify("textDocument/didChange", { n: 2 });
        expect(primary.sent.map((m) => m.method)).toEqual(["initialize"]);
        await initialize(primary);
        expect(primary.sent.map((m) => m.method)).toEqual(["initialize", "initialized", "textDocument/didOpen", "textDocument/didChange"]);
        server.notify("textDocument/didChange", { n: 3 });
        expect(primary.sent.at(-1)).toMatchObject({ params: { n: 3 } }); // synchronous once initialized
    });

    it("relays remote messages between the servers and answers the asking one", async () => {
        const { primary, secondary } = setup();
        primary.receive({ jsonrpc: "2.0", method: "remote/notification", params: { x: 1 } });
        expect(secondary.sent.at(-1)).toMatchObject({ method: "remote/notification", params: { x: 1 } });
        primary.receive({ jsonrpc: "2.0", id: 7, method: "remote/request", params: { q: 1 } });
        const relayed = secondary.sent.at(-1)!;
        expect(relayed).toMatchObject({ method: "remote/request", params: { q: 1 } });
        expect(typeof relayed.id).toBe("string");
        secondary.receive({ jsonrpc: "2.0", id: relayed.id, result: { a: 2 } });
        await tick();
        expect(primary.sent.at(-1)).toEqual({ jsonrpc: "2.0", id: 7, result: { a: 2 } });
    });

    it("writes a graphical edit into the editor of its document and reports whether it was applied", async () => {
        const { server, primary } = setup();
        const written: unknown[] = [];
        server.attach("file:///a.hyl", (edits) => (written.push(...edits), true));
        const edit = { range: { start: { line: 0, character: 0 }, end: { line: 0, character: 1 } }, newText: "x" };
        primary.receive({
            jsonrpc: "2.0", id: 3, method: "workspace/applyEdit",
            params: { edit: { documentChanges: [{ textDocument: { uri: "file:///a.hyl", version: 1 }, edits: [edit] }] } },
        });
        await tick();
        expect(written).toEqual([edit]);
        expect(primary.sent.at(-1)).toEqual({ jsonrpc: "2.0", id: 3, result: { applied: true } });
        primary.receive({
            jsonrpc: "2.0", id: 4, method: "workspace/applyEdit",
            params: { edit: { documentChanges: [{ textDocument: { uri: "file:///other.hyl", version: 1 }, edits: [edit] }] } },
        });
        await tick();
        expect(primary.sent.at(-1)).toEqual({ jsonrpc: "2.0", id: 4, result: { applied: false } });
    });

    it("sends PDF renders to the layout worker and hands notifications to their subscribers", async () => {
        const { server, primary, secondary } = setup();
        const pending = server.renderPdf("classDiagram {}");
        const request = secondary.sent.at(-1)!;
        expect(request).toMatchObject({ method: "sqa/renderPdf", params: { source: "classDiagram {}" } });
        secondary.receive({ jsonrpc: "2.0", id: request.id, result: { pdf: null, errors: ["e"] } });
        await expect(pending).resolves.toEqual({ pdf: null, errors: ["e"] });
        const seen: unknown[] = [];
        server.on("textDocument/publishDiagnostics", (p) => seen.push(p));
        primary.receive({ jsonrpc: "2.0", method: "textDocument/publishDiagnostics", params: { uri: "u", diagnostics: [] } });
        expect(seen).toEqual([{ uri: "u", diagnostics: [] }]);
    });
});
