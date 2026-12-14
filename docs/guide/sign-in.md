# Signing in

## Sign in with SQA

The login page shows **Sign in with SQA**. It takes you to the institute's sign-in page
(Keycloak), where you use your usual SQA account, and then back to the page you wanted to open.
When this is the installation's only way in (no password form), the login page skips the button
and takes you there at once; it shows the button after you signed out, after a failed sign-in,
and if the last automatic attempt just now did not get you in.
Your account in the tool is created on your first sign-in; your name and email come from the
institute account and are updated every time you sign in.

- **Administrators** are the members of a group in the institute's user directory. Joining or
  leaving that group takes effect the next time you sign in.
- **Signing out** (account menu) ends your session in the tool. If the institute sign-in is still
  open in your browser, **Sign in with SQA** may sign you straight back in without asking for a
  password; close the browser to end that too, unless your installation also signs you out there.
  After signing out the login page waits for you to press the button, also when it would
  otherwise go to the institute sign-in by itself.
- An account signed in this way has **no password** in the tool: change it in the institute
  account, not under *Settings*.
- **Agent tokens** and **share links** do not depend on how you sign in; they keep working.

If signing in fails, the login page says why in general terms (expired attempt, cancelled,
account disabled, sign-in service unreachable). Start again from the login page; an attempt is
valid for ten minutes and only in the browser that started it.

## Local accounts

Development and test installations may use local accounts (username and password, created by an
administrator) instead of, or next to, the institute sign-in. On a regular installation the
password form is hidden. Only in an emergency, when the institute sign-in is broken, an
administrator can switch on *emergency access*: the form then appears under the button and admits
local administrator accounts only.

## Installations without HTTPS

An installation that is reachable only by IP address over plain `http://` works, but browsers
treat it as insecure: the app is not kept for offline use (no service worker, every visit loads
from the server), copy buttons that use the clipboard may not work, and everything you send,
including the sign-in, crosses the network unencrypted. Use such an installation only on a
trusted network.
