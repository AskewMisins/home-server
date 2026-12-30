# Server manual

Everything in a grey box is typed on the server itself, or through SSH. Lines with `sudo` ask for your password on the server.

## Is everything all right?

```
uptime
free -h
df -h
docker ps -a
```

- `free -h`: look at **available**, not at free. Linux uses empty memory to be faster, and gives it back.
- `df -h`: a drive that is more than 95% full gives trouble soon.
- `docker ps -a`: every container should say **Up**.

## One app doesn't work

1. Tap the app here and read its **logs**. The reason is mostly in the last lines.
2. Tap **Restart**. That solves a lot.
3. Still broken? Then something about it changed. Think of the last thing you did: an update, a new password, a moved folder.

By hand:

```
docker logs --tail 50 NAME
docker restart NAME
```

You changed its compose file? Go to the folder with that file and type:

```
docker compose up -d
```

## Docker is off, or doesn't answer

This page still works then, because it doesn't run in Docker. Tap **Restart Docker**, or type:

```
sudo systemctl status docker
sudo systemctl restart docker
sudo journalctl -u docker -n 50
```

Give it some minutes. Databases need time after a hard stop, and every new restart makes them begin again.

## A drive is missing

```
lsblk
sudo mount -a
```

- Is the drive **in** the list of `lsblk`? Then `sudo mount -a` brings it back. Restart the apps that use it.
- Is it **not** in the list? Check the cable and the power, with the server switched off.
- **Never format a drive to repair it.** That deletes everything on it.

## A drive is almost full

Tap **Storage** to see what takes the space. Docker keeps old versions of your apps too. This shows how much, and the second line removes only versions no container uses:

```
docker system df
docker image prune -a
```

Don't use anything with `volume prune`, unless you know exactly what's in there.

## The server is slow

```
docker stats --no-stream
cat /proc/pressure/memory
cat /proc/pressure/io
```

The first one shows which app is busy. In the other two, look at `avg60`. Above 20 for a longer time means it's waiting for memory (memory) or for a drive (io).

## The last backup is too old

Run it by hand and read what it says:

```
sudo ~/home-server/backup.sh
```

A full or missing backup drive is the most common reason.

## An update waits for a restart

Tap **Restart the server**, or type:

```
sudo reboot
```

Don't pull the plug. It's back in a few minutes.

## This dashboard itself

```
systemctl status dashboard
journalctl -u dashboard -n 50
sudo systemctl restart dashboard
```

Forgot the password? Choose a new one:

```
python3 ~/home-server/dashboard.py --password
```
