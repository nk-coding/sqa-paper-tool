/**
 * A person's own login to git (ADR 13, docs/develop/auth.md "Personal git tokens"): the tokens, the
 * browser sign-in a git credential helper starts at `/authorize-git`, and the one-time setup commands.
 */
import { useLocalStorage } from "@vueuse/core";
import { request } from "@/lib/api";
import { STORAGE_KEYS } from "@/lib/storageKeys";

export const GIT_TOKEN_DAYS = 180;
export const GIT_TOKEN_MAX_DAYS = 365;

export interface GitToken {
    id: string;
    name: string;
    prefix: string;
    created_at: string;
    expires_at: string;
    last_used_at: string | null;
}

/** What a credential helper has to know about this server. */
export interface GitSetup {
    /** scheme://host[:port], without the app's path prefix: git keeps one login per host. */
    origin: string;
    client_id: string;
    authorize_url: string;
    token_url: string;
}

const SIGN_IN_FIELDS = ["client_id", "response_type", "redirect_uri", "state", "code_challenge", "code_challenge_method"] as const;
export type GitSignInRequest = Record<(typeof SIGN_IN_FIELDS)[number], string>;

/** The helper's request from the page's query; a missing or repeated field is empty, which the server refuses. */
export function signInRequest(query: Record<string, unknown>): GitSignInRequest {
    const text = (v: unknown) => (typeof v === "string" ? v : "");
    return Object.fromEntries(SIGN_IN_FIELDS.map((k) => [k, text(query[k])])) as GitSignInRequest;
}

export const gitLoginApi = {
    setup: () => request<GitSetup>("/git/setup"),
    tokens: () => request<GitToken[]>("/git/tokens"),
    create: (name: string, days: number) =>
        request<{ token: GitToken; secret: string }>("/git/tokens", { body: { name, expires_days: days } }),
    revoke: (id: string) => request<void>(`/git/tokens/${encodeURIComponent(id)}`, { method: "DELETE" }),
    check: (body: GitSignInRequest) => request<{ days: number }>("/git/signin/check", { body }),
    decide: (body: GitSignInRequest, approve: boolean) =>
        request<{ redirect: string }>("/git/signin/decide", { body: { ...body, approve } }),
};

/**
 * The commands that tell git's credential helpers about this server, once per computer. Git Credential
 * Manager and git-credential-oauth name the two addresses differently; setting both fits either. One plain
 * command per line without quotes or `&&`, so bash, PowerShell and cmd all take them. Full addresses:
 * a bare path is read as a file by some .NET versions Git Credential Manager runs on.
 */
export function gitSetupCommands(s: GitSetup): string {
    const values: [string, string][] = [
        ["oauthClientId", s.client_id],
        ["oauthAuthorizeEndpoint", s.authorize_url],
        ["oauthTokenEndpoint", s.token_url],
        ["oauthAuthURL", s.authorize_url],
        ["oauthTokenURL", s.token_url],
    ];
    return values.map(([key, value]) => `git config --global credential.${s.origin}.${key} ${value}`).join("\n");
}

/** Connects the repository the person is in to the project and pushes it. */
export function connectCommands(cloneUrl: string): string {
    return `git remote add paper ${cloneUrl}\ngit push -u paper HEAD:main`;
}

/** "Don't show again" of the setup hint: kept in this browser, since the setup is per computer, not per account. */
export const useGitSetupHidden = () => useLocalStorage(STORAGE_KEYS.gitSetupHidden, false);
