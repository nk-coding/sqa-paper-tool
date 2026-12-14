/**
 * One HyLiMo language server in a module worker (adapted from note's `plugin-hylimo`, MIT, same
 * author). Two of these run per page (`languageServer.ts`): the primary holds the documents and
 * answers the editor, the secondary lays diagrams out; which one a worker is, the page says after
 * start-up with `remote/setId`. In a worker because a layout is a synchronous interpreter run.
 *
 * One request of our own: {@link RENDER_PDF} renders a source to the paper's PDF (`render.ts`). The
 * page sends it to the secondary, so an export never stalls typing.
 */
import { DiagramEngine } from "@hylimo/diagram";
import { LanguageServer } from "@hylimo/language-server";
import { BrowserMessageReader, BrowserMessageWriter, createConnection } from "vscode-languageserver/browser.js";
import { defaultDiagramConfig, defaultEditorConfig, defaultSharedSettings, MAX_EXECUTION_STEPS, RENDER_PDF } from "./defaults";
import { renderPdf } from "./render";

const connection = createConnection(new BrowserMessageReader(self), new BrowserMessageWriter(self));

new LanguageServer({
    defaultConfig: { diagramConfig: defaultDiagramConfig("light"), settings: defaultSharedSettings, editorConfig: defaultEditorConfig },
    connection,
    additionalInterpreterModules: [],
    maxExecutionSteps: MAX_EXECUTION_STEPS,
}).listen();

let engine: DiagramEngine | null = null;

connection.onRequest(RENDER_PDF, async (params: { source: string }) => {
    engine ??= new DiagramEngine([], MAX_EXECUTION_STEPS);
    return renderPdf(engine, params.source);
});
