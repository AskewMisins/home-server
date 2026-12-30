# Getting the whole server back

The order is what matters. Count on one day, and most of it is waiting.

1. **Linux**, with the same user name as before.
2. **The data drives.** Mount them. Never format a drive with data on it.
3. **Your files** from the backup, in the home folder. Keep who owns each file (`cp -a`, or `tar` as root).
4. **Docker.**
5. **The private network**, so the rest can be done from anywhere.
6. **The apps**, one at a time: `docker compose up -d` in each folder.
7. **The databases** that were saved as text: start the database alone, give it the copy, then start the app.
8. **The nightly backup itself.** Everybody forgets this one.

## Test it before you need it

Once every half year, unpack one backup into an empty folder and start one app from it on another computer.
