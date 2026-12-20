# Notifications

The app tells you what happens in the review of your projects: new comments and replies, being
mentioned, suggestions and their decisions, claims, reviews and sign-offs. Not file changes or builds.

## The bell

The bell at the bottom of the left rail (above the settings gear) shows a dot while you have unread
notifications; its tooltip says how many. Click it for your inbox: who did what, in which project and
file, a short excerpt and when. Unread rows are bold. *Unread* / *All* switches the list, the double
check mark marks everything as read. Clicking a row opens the project there: the file at the passage
with its card focused in the review margin (a validation group opens in the *Claims* area), and the row
counts as read. Arrow keys move through the rows, Enter opens one.

The list refreshes when you open it, when you come back to the window and every minute. Read
notifications are kept for 90 days, unread ones for 180. When you leave a project, its notifications
disappear from your inbox.

You never get a notification about what you did yourself, also not about what your agent tokens or the
project chat did for you. What an agent did for someone else reads "Anna (via agent)".

## Mentions

Type `@` in a comment, a reply or while editing your comment, and the project's members are offered;
keep typing to narrow the list (username or name), pick one with the arrow keys and Enter (or Tab, or a
click). Saved, the mention shows as a pill with the member's name, and the member is notified, even if
they only want *@mentions*. Only members can be mentioned: `@someone` who is not a member stays plain text
and nobody hears of it. Editing a comment notifies only people it newly mentions.

## What you hear about: the watch level

Each project has its own level, and only you set yours: Project settings → *Notifications*.

| level | you hear about |
|---|---|
| *All activity* | every new comment thread, reply, suggestion, claim, review and sign-off |
| *Participating and @mentions* (default) | replies in threads you started or wrote in, decisions on your suggestions, reviews of your claims, sign-offs of groups you created or signed, and mentions |
| *@mentions only* | only when someone mentions you |
| *Off* | nothing from this project |

The owner of a project that [archives itself](./writing) (*Automatic archiving*) hears about it a week
before, whatever their level.

Only members receive notifications. Visitors through a share link (signed in or not) and agent tokens
never do.

## By mail or in Rocket.Chat

If the server has them switched on, notifications can also reach you by mail or as a Rocket.Chat
message from the bot: Settings (the gear) → *Notifications*. Each channel shows whether it is
*verified*, *waiting for confirmation*, *paused* or *not enabled on this server*.

- **Mail** goes to your directory address, which counts as confirmed. To use another address, type it
  and save: it gets a confirmation link, and nothing else, until you open the link while signed in.
  Clear the field to go back to the directory address.
- **Rocket.Chat**: type your Rocket.Chat username and save; the bot sends you a 6-digit code, which you
  type in the same place within 15 minutes.
- **How often**: *Soon* (default) bundles one project's updates once nothing new came for 10 minutes (2
  for a mention), at the latest after an hour; *Hourly* and *Daily* (at the hour you pick, in your time
  zone) send one digest for all projects; *Off* sends nothing.

What you already read in the app is not sent. A message says who did what where, quotes the comment,
suggestion, claim or note (up to 1,000 characters) and links to it; it never contains paper text. At
most 12 messages an hour reach you per channel. Each mail has a link to stop these mails at once. If a
channel keeps failing, it pauses and says why; saving it again resumes it. The project's
*Notifications* section shows where your messages go.
