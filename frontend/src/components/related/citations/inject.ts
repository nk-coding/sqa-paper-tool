import type { InjectionKey } from "vue";
import type { useReferenceCard } from "./useReferenceCard";

export type ReferenceCardApi = ReturnType<typeof useReferenceCard>;
/** The reference card of the surface a marker is in (ReferenceCardHost). */
export const REFERENCE_CARD: InjectionKey<ReferenceCardApi> = Symbol("reference-card");
