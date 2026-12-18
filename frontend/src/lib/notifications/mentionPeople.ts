/**
 * The project's members as the comment boxes' @-autocomplete offers them (ADR 6 §2): loaded once per
 * project from `GET /projects/{id}/members` (members only: share-link guests get names without usernames
 * and no autocomplete), shared by every comment box of the project.
 */
import { shallowRef, type Ref } from "vue";
import { request } from "@/lib/api";
import type { MentionPerson } from "./mentions";

interface MemberRow {
    user_id: string;
    username?: string;
    display_name: string;
}

const cache = new Map<string, Ref<MentionPerson[]>>();

export function mentionPeople(projectId: string): Ref<MentionPerson[]> {
    let people = cache.get(projectId);
    if (people) return people;
    people = shallowRef<MentionPerson[]>([]);
    cache.set(projectId, people);
    const target = people;
    request<MemberRow[]>(`/projects/${encodeURIComponent(projectId)}/members`)
        .then((rows) => {
            target.value = rows.filter((r) => r.username).map((r) => ({ id: r.user_id, username: r.username!, display_name: r.display_name }));
        })
        .catch(() => cache.delete(projectId));
    return people;
}
