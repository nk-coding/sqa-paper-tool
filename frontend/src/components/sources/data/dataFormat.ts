/** Which data viewer a `data` source opens in, by its format (`csv`, `tsv`, `json`, `log`). */
export type DataView = "table" | "json" | "log";

export function dataView(format: string | null | undefined): DataView {
    const f = String(format ?? "").toLowerCase();
    if (f === "csv" || f === "tsv") return "table";
    return f === "json" ? "json" : "log";
}
