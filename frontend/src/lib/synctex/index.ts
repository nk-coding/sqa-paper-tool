export { parseSyncTex, type Block, type PdfSyncObject } from "./synctexjs";
export {
    columnBySurroundingText, findInput, forwardSearch, inverseSearch, normalizeSyncPath,
    type PdfPosition, type SourcePosition,
} from "./locate";
export { gunzipText, loadSyncTex } from "./load";
export { forwardSearchRange, lineSpan, type PageRects } from "./range";
