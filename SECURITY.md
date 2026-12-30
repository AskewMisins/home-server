# Security

**Found a weak spot? Please tell me in private first,** so it can be fixed before everybody knows about it.

1. Open the **Security** tab of this project on GitHub.
2. Press **Report a vulnerability**.
3. Say what you found, how to do it again, and what somebody could do with it.

Leave out real passwords and addresses. I'm one person and not a programmer, so give me some days to answer. I can't pay for it, but I'll say thank you by name if you want that.

Not a security problem, just broken? Then a normal [issue](https://github.com/AskewMisins/home-server/issues) is right.

## Which version gets fixes

Only the newest one.

## What to expect

- **Its user can use Docker,** and that is as powerful as an administrator. Whoever has your password can restart your apps and read their logs.
- **The password** is kept scrambled in the folder `data`, which only you can open. Only `settings.ini` can hold a secret in plain text: the key of your Telegram bot.
- **It has no lock on the line by itself.** Use it through Tailscale, or only on your own home network.
- **A backup file has your passwords in it.** Only its owner can read it. Keep it that way when you copy it somewhere.

No outside expert has checked the code.
