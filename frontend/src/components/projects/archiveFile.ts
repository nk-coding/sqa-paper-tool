/** What *Import project* takes: a `.zip`, be it a project archive (`<slug>.sqaproj.zip`, ADR 8) or an
 *  ordinary LaTeX project (Overleaf's download). The import job tells them apart by their content. */
export function isProjectZip(file: Pick<File, "name" | "type">): boolean {
    return /\.zip$/i.test(file.name) || file.type === "application/zip" || file.type === "application/x-zip-compressed";
}
