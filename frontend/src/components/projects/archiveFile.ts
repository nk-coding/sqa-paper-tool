/** A project archive (ADR 8) by its name: `<slug>.sqaproj.zip`, or any `.zip` someone renamed. */
export function isProjectArchive(file: Pick<File, "name" | "type">): boolean {
    return /\.zip$/i.test(file.name) || file.type === "application/zip" || file.type === "application/x-zip-compressed";
}
