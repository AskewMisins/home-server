# Home server dashboard

**One page on your phone that shows how your home server is doing: every container, the processor and memory, the drives, the last backup, and what went wrong.** You can read the logs and restart an app from it.

![Keep it at home. Home network or VPN only. Never open to the internet. Use it at your own risk, there is no guarantee.](docs/safety.svg)

![The dashboard on a phone, with ten numbered boxes: the status, the problem, the processor, the storage button, the backup, a container, a container that stopped, the last 24 hours, the manual, and the buttons to restart Docker or the server](docs/guide/1-overview.jpg)

[Why I made it](#why-i-made-it) · [Try it first](#try-it-first) · [Set it up](#set-it-up) · [How to use it](#how-to-use-it) · [Is it safe?](#is-it-safe) · [What isn't tested](#what-isnt-tested)

> [!WARNING]
> **Keep it at home.** Use it on your home network, or from outside through a VPN like Tailscale or WireGuard. If you open it to the internet anyway, that's at your own risk, and nobody can promise that it's safe.

## Why I made it

I wanted to know with one look if everything at home still works. Most dashboards run in Docker, together with the apps they watch. So when Docker stops, the dashboard is gone too, right when you need it.

**That's why this one runs on the computer itself, not in Docker.** Docker once stopped answering on my own server, and every app went down with it. The dashboard was still there, said what was wrong, and had the button to start Docker again.

It needs nothing except Python, which is already on almost every Linux.

## Try it first

This shows a made-up server. It reads nothing real and changes nothing.

```bash
git clone https://github.com/AskewMisins/home-server.git
cd home-server
python3 dashboard.py --demo
```

Open `http://127.0.0.1:8099` on the same computer. Stop it with Ctrl and C.

## Set it up

**You need** Linux with systemd (Ubuntu, Debian and most others) and Python 3.10 or newer. Docker is what it's made for, but it also works without.

**1. Get it on the server**

```bash
cd ~
git clone https://github.com/AskewMisins/home-server.git
cd home-server
```

**2. Choose a password.** You need it to open the page, and once more for every button that changes something.

```bash
python3 dashboard.py --password
```

**3. Tell it about your drives.** Everything in this file is explained in it. You can also skip this step, then it finds your drives by itself. But it can only warn you about a missing drive if you put its name in here.

```bash
cp settings.example.ini settings.ini
chmod 600 settings.ini
nano settings.ini
```

**4. Let it see Docker.** Log out and in again after this. Does `docker ps` already work without `sudo`? Then skip it.

```bash
sudo usermod -aG docker $USER
```

**5. Let it start by itself, on the computer and not in Docker**

```bash
sed "s/yourname/$USER/g" dashboard.service | sudo tee /etc/systemd/system/dashboard.service
sudo systemctl daemon-reload
sudo systemctl enable --now dashboard
systemctl status dashboard
```

It should say **active (running)**. Leave with the letter `q`.

**6. Open it on your phone.** The best way is with [Tailscale](https://tailscale.com/kb/1017/install). It works from everywhere, and only your own devices can reach it. This line gives you the address:

```bash
sudo tailscale serve --bg --https=8459 http://127.0.0.1:8099
```

**Or only on your home network.** Put `listen = 0.0.0.0` in `settings.ini`, type `sudo systemctl restart dashboard`, and open `http://` with the address of your server and `:8099` behind it. Your password goes over your Wi-Fi without a lock on it this way, so use a password you don't use anywhere else.

In your browser's menu, choose **Add to home screen**, and it looks like an app.

**7. The buttons for Docker and the server (you can skip this).** Without this step they show you what to type instead. These lines allow exactly three things without a password: start Docker, restart Docker and restart the server.

```bash
echo "$USER ALL=(root) NOPASSWD: /usr/bin/systemctl start docker, /usr/bin/systemctl restart docker, /usr/bin/systemctl reboot" | sudo tee /etc/sudoers.d/dashboard
sudo chmod 440 /etc/sudoers.d/dashboard
sudo visudo -c
```

The last line should end with **parsed OK** everywhere.

**Extra: [a message on your phone when something breaks](docs/telegram.md),** through a Telegram bot of your own.

**Extra: a nightly backup** of the settings and databases of all your apps: `backup.sh`. Change `WHAT` and `DRIVE` at the top to your own folders and run it once with `sudo ./backup.sh`. Then type `sudo crontab -e` and add this line, with your own name in it:

```text
30 4 * * * /home/yourname/home-server/backup.sh >> /var/log/my-backup.log 2>&1
```

It needs `sqlite3` and `rsync`. **It doesn't copy your photos and films,** those need their own copy. How to get everything back is in [restore.md](docs/restore.md). You have another backup already? The dashboard can watch that one too, see `[backup]` in the settings.

## How to use it

The numbers are the ones in the picture at the top. It comes from the demo, so everything in it is made up.

1. **The status.** Green is good. Red says how many problems there are.
2. **What's wrong,** in plain words.
3. **The system:** processor, memory, graphics card, temperature, and how long it has been running.
4. **Storage.** Tap it to see what takes the space.
5. **The last backup:** when, how big, and how many are kept. It turns red when it's too old.
6. **Every container.** Green runs, yellow needs a look, red has stopped.
7. **Containers that belong together** get their own group.
8. **The last 24 hours:** what broke, and when it was fixed.
9. **A manual** with the checks and fixes that work on every server.
10. **Start or restart Docker, or restart the whole server.** There's no button to switch it off, because you can't switch it on again from your phone.

### When an app breaks

![A container that stopped, with three numbered boxes: the button for the logs, the button to restart it, and the logs themselves](docs/guide/2-container.jpg)

1. **Logs:** what the app wrote. The reason is mostly in the last lines.
2. **Restart:** only this container. It asks for your password.
3. **The last 120 lines,** newest at the bottom.

A running container also shows how much processor and memory it uses.

### When Docker itself stops

![The dashboard while Docker is off, with three numbered boxes: the problem, the line that this page still works, and the button to start Docker](docs/guide/4-docker-off.jpg)

This picture is real. It's from the test computer, with Docker switched off on purpose.

1. **It tells you that Docker is off,** or that it doesn't answer.
2. **The page still works,** because it doesn't run in Docker.
3. **Start Docker** from your phone. All containers that were running come back by themselves, if their compose file has a `restart` line.

### What takes the space

![The storage page with three numbered boxes: a pie of all space, how long a drive has room, and a coloured block for photos](docs/guide/3-storage.jpg)

1. **All drives in one pie.** Each colour is one kind of thing.
2. **How long there is room,** if it goes on like the last weeks. This needs a few days of counting first.
3. **One block for each kind,** with what came in this week.

It counts by itself every morning. The first time, tap **Count now**.

## How it knows that something is wrong

- **A problem counts after about two minutes,** so a short restart gives no message. You hear it once, and once more when it's fixed.
- **It warns about:** a container that stopped, is unhealthy or keeps restarting, Docker that's off or doesn't answer, a drive that's missing or almost full, a backup that's too old, and a system service that failed.
- **A container that did its job and ended well** is grey, not red.

## Is it safe?

- **Nothing without the password,** and ten wrong ones close the door for 15 minutes.
- **It can only do four things:** restart a container, start Docker, restart Docker and restart the server. It can't delete anything.
- **It sends nothing away.** Only if you set up Telegram, the message about a problem goes through Telegram.
- **Its user can use Docker,** and that is as powerful as an administrator. That's true for every program that manages Docker. So don't put it on a computer you share with people you don't trust.
- **Logs can have private things in them.** Look before you show them to somebody.

No outside expert has checked the code.

## What isn't tested

I followed these steps on an empty test computer with Ubuntu 24.04. Docker was switched off and frozen, a drive was pulled, an app was killed and the computer was restarted. The dashboard stayed up or came back each time.

Not tried yet:

- **Other kinds of Linux,** and a Raspberry Pi.
- **The Tailscale step with this exact version.** My own dashboard has worked that way for a long time.
- **Temperatures and AMD graphics cards on many computers.** Every computer names them differently. What it can't find, it leaves out.
- **The Telegram message with the real Telegram.** It was tested with a pretend one.
- **The buttons with many containers.** The test computer had two. Only the reading part was also tried on my own server, with 38.

## What's coming

This project isn't abandoned. I use the bigger version of it every day.

- **See which apps have an update waiting.**
- **Tap a block on the storage page** to see what's inside.

What changed so far is in the [list of changes](CHANGELOG.md).

**No server yet?** [Magic Wizard](https://github.com/AskewMisins/magic-wizard) sets one up for you, step by step.

## Can I help?

**Ideas and bug reports: yes, please.** At the bottom of the page is **Report a problem**. It makes a short text without names or addresses, and you decide if you send it. Or [open an issue](https://github.com/AskewMisins/home-server/issues). Found a weak spot? [Tell me in private](SECURITY.md).

**Code: not for now.** This runs on people's servers. I don't want to answer for something a stranger hid in it, so I don't take code from others. That's no judgement about you.

**Want to do it your own way?** Go ahead. Make your own copy, change it and share it.

## For programmers

| Part | What it is |
|---|---|
| `dashboard.py` | The whole program: looks at the system and at Docker, and serves the page |
| `page/` | The page itself, without any outside library |
| `demo.py` | The made-up server |
| `dashboard.service` | Starts it on the computer itself |
| `backup.sh` | The nightly backup |
| `docs/manual.md` | The manual behind the button. Write your own things in it |

Test it with `python3 -m unittest discover tests`.

## How it was made

I'm not a programmer. The idea, the look and the rules are mine, and I send it back when it's wrong. [Claude](https://claude.com/claude-code) wrote the code.

## Free to use

[MIT licence](LICENSE): use it, change it, share it. Docker and your apps belong to the people who make them, and each has its own licence.
