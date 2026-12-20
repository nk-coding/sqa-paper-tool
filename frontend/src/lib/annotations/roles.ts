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
    /** Mark a passage as needing evidence (members and agents; not share-link guests, see `guestRights`). */
    needsEvidence: boolean;
    /** Change project data (references, insert text). */
    edit: boolean;
}

/** Commenters comment and mark passages as needing evidence; editors also link claims, suggest edits and
 *  accept/reject them. */
export function rightsOf(role: ProjectRole | null | undefined): AnnotationRights {
    const edit = roleAtLeast(role, "editor");
    const comment = roleAtLeast(role, "commenter");
    return { comment, claim: edit, suggest: edit, decide: edit, needsEvidence: comment, edit };
}

/** A share-link guest's rights with the same role: no needs-evidence marks (the server refuses them). */
export function guestRights(rights: AnnotationRights, guest: boolean): AnnotationRights {
    return guest ? { ...rights, needsEvidence: false } : rights;
}
