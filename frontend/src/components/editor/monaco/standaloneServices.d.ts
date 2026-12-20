// Monaco internals used by setup.ts (hintLayer.ts): the standalone service registry and the layout
// service's id. Typed only as far as they are used.
declare module "monaco-editor/editor/standalone/browser/standaloneServices.js" {
    export const StandaloneServices: { get(serviceId: unknown): unknown };
}
declare module "monaco-editor/platform/layout/browser/layoutService.js" {
    export const ILayoutService: unknown;
}
