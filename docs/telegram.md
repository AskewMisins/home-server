# A message on your phone when something breaks

A bot is an account in Telegram that a program uses instead of a person. It's free and takes about ten minutes. The bot only sends. It can't be used to change something on your server.

## 1. Make the bot

1. In Telegram, search for `BotFather`. Take the one with the **blue check mark**, because there are fakes.
2. Tap **Start** and send `/newbot`.
3. Give it a name. You can change that later.
4. Give it a username that ends in `bot`. Nobody else may have it.
5. BotFather sends you a long key, the **token**. Whoever has it is your bot, so keep it to yourself.

## 2. Write to it first

Open your new bot, tap **Start** and send it one word. Nothing comes back yet, and that's right. A bot may not write to you before you have written to it.

## 3. Find your own number

Put your token in this line, in the place of `TOKEN`, and type it on the server:

```bash
curl -s "https://api.telegram.org/botTOKEN/getUpdates" | grep -o '"chat":{"id":[0-9-]*'
```

The number you see is you. Nothing there? Send the bot another word and try again.

## 4. Put both in the settings

Open `settings.ini` and fill in the last part:

```ini
[telegram]
token = the-long-key-from-BotFather
chat = 123456789
```

Then make sure only you can read that file:

```bash
chmod 600 ~/home-server/settings.ini
```

## 5. Try it

Stop an app on purpose, for example `docker stop navidrome`. After about two minutes you get a message. Start it again, and you get another one.
