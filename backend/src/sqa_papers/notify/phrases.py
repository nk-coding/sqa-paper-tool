"""The words of external messages, German and English (content, like the UI catalogues)."""

from __future__ import annotations

PHRASES: dict[str, dict[str, str]] = {
    "en": {
        "comment.thread": "{actor} started a comment thread",
        "comment.reply": "{actor} replied to a comment",
        "comment.mention": "{actor} mentioned you",
        "mention": "{actor} mentioned you",
        "comment.resolved": "{actor} resolved a comment thread",
        "comment.reopened": "{actor} reopened a comment thread",
        "suggestion.created": "{actor} suggested an edit",
        "suggestion.accepted": "{actor} accepted a suggestion",
        "suggestion.rejected": "{actor} rejected a suggestion",
        "claim.created": "{actor} added a claim",
        "claim.reviewed": "{actor} marked a claim {state}",
        "group.signed_off": "{actor} signed off the group “{name}”",
        "group.revoked": "{actor} withdrew the sign-off of “{name}”",
        "project.auto_archive_soon": "The project will be archived automatically on {date} unless there "
                                     "is activity",
        "quotes.found": "The search for passages in “{name}” ran",
        "verified": "verified", "disputed": "disputed", "rejected": "rejected",
        "in": "in {path}", "someone": "Someone", "via_agent": "{name} (via agent)",
        "open": "Open", "more_text": "… (continued in the app)",
        "subject_one": "{project}: {line}", "subject_many": "{project}: {n} updates",
        "subject_digest": "{n} updates in your projects",
        "more": "{names} and {others} others: {n} more updates in the app",
        "more_few": "{names}: {n} more updates in the app",
        "footer": "Change what you receive", "unsubscribe": "Stop these messages",
        "confirm_mail_subject": "Confirm your address for notifications",
        "confirm_mail": "Open this link while signed in to receive notifications at this address. "
                        "It is valid for 24 hours. If you did not ask for this, ignore this message.",
        "confirm_code_subject": "Your confirmation code",
        "confirm_code": "Your code for notifications in this chat: {code}\nType it into the "
                        "Notifications section of your account settings within 15 minutes.",
    },
    "de": {
        "comment.thread": "{actor} hat einen Kommentar begonnen",
        "comment.reply": "{actor} hat auf einen Kommentar geantwortet",
        "comment.mention": "{actor} hat dich erwähnt",
        "mention": "{actor} hat dich erwähnt",
        "comment.resolved": "{actor} hat einen Kommentar erledigt",
        "comment.reopened": "{actor} hat einen Kommentar wieder geöffnet",
        "suggestion.created": "{actor} hat eine Änderung vorgeschlagen",
        "suggestion.accepted": "{actor} hat einen Vorschlag angenommen",
        "suggestion.rejected": "{actor} hat einen Vorschlag abgelehnt",
        "claim.created": "{actor} hat eine Aussage angelegt",
        "claim.reviewed": "{actor} hat eine Aussage {state} markiert",
        "group.signed_off": "{actor} hat die Gruppe „{name}“ abgezeichnet",
        "group.revoked": "{actor} hat die Abzeichnung von „{name}“ zurückgezogen",
        "project.auto_archive_soon": "Das Projekt wird am {date} automatisch archiviert, wenn bis dahin "
                                     "nichts passiert",
        "quotes.found": "Die Suche nach Stellen in „{name}“ ist gelaufen",
        "verified": "als geprüft", "disputed": "als strittig", "rejected": "als abgelehnt",
        "in": "in {path}", "someone": "Jemand", "via_agent": "{name} (über Agent)",
        "open": "Öffnen", "more_text": "… (weiter in der Anwendung)",
        "subject_one": "{project}: {line}", "subject_many": "{project}: {n} Neuigkeiten",
        "subject_digest": "{n} Neuigkeiten in deinen Projekten",
        "more": "{names} und {others} weitere: {n} weitere Neuigkeiten in der Anwendung",
        "more_few": "{names}: {n} weitere Neuigkeiten in der Anwendung",
        "footer": "Ändern, was du bekommst", "unsubscribe": "Diese Nachrichten abbestellen",
        "confirm_mail_subject": "Bestätige deine Adresse für Benachrichtigungen",
        "confirm_mail": "Öffne diesen Link, während du angemeldet bist, um Benachrichtigungen an diese "
                        "Adresse zu bekommen. Er gilt 24 Stunden. Wenn du das nicht angefordert hast, "
                        "ignoriere diese Nachricht.",
        "confirm_code_subject": "Dein Bestätigungscode",
        "confirm_code": "Dein Code für Benachrichtigungen in diesem Chat: {code}\nGib ihn innerhalb von "
                        "15 Minuten im Abschnitt Benachrichtigungen deiner Kontoeinstellungen ein.",
    },
}


def phrase(language: str, key: str, **values) -> str:
    table = PHRASES.get(language) or PHRASES["en"]
    return table.get(key, PHRASES["en"].get(key, key)).format(**values)
