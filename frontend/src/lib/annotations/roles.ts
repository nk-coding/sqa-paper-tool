/** What a project role may do with annotations (viewer < commenter < editor < owner). Owner: G. */
import type { ProjectRole } from "@/components/editor/context";

const ORDER: ProjectRole[] = ["viewer", "commenter", "editor", "owner"];

export function roleAtLeast(role: ProjectRole | null | undefined, min: ProjectRole): boolean {
    return !!role && ORDER.indexOf(role) >= ORDER.indexOf(min);
}

export interface AnnotationRights {
    comment: boolean;
    claim: boolean;
    suggest: boolean;
    decide: boolean;
    /** Change project data (references, insert text). */
    edit: boolean;
}

/** Commenters comment; editors also link claims, suggest edits and accept/reject them. */
export function rightsOf(role: ProjectRole | null | undefined): AnnotationRights {
    const edit = roleAtLeast(role, "editor");
    return { comment: roleAtLeast(role, "commenter"), claim: edit, suggest: edit, decide: edit, edit };
}
