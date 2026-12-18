/**
 * The signed-in person as the account controls show them (the rails' UserMenu, the phone's account
 * sheet): initials for the avatar, and signing out (back to the login page).
 */
import { useRouter } from "vue-router";
import { useAuthStore } from "@/stores/auth";

/** Two letters for the avatar: first and last name's initials, else the name's first two letters. */
export function initialsOf(user: { display_name?: string | null; username: string } | null | undefined): string {
    const name = user?.display_name?.trim() || user?.username || "?";
    const parts = name.split(/\s+/).filter((p) => /^\p{L}/u.test(p));
    const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : name.slice(0, 2);
    return letters.toUpperCase();
}

export function useSignOut(): () => Promise<void> {
    const auth = useAuthStore();
    const router = useRouter();
    return async () => {
        await auth.logout();
        await router.push({ name: "login" });
    };
}
