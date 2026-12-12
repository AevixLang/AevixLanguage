# Aevix Dungeon

A short, playable example written entirely in Aevix. It has two rooms,
turn-based attacks, a guard action that blocks the next surviving enemy
strike, and one potion. It uses typed terminal input and always restores
terminal mode on normal exit.

```sh
cd examples/aevix-dungeon
aevix test
aevix run
```

Press **A** to attack, **G** to guard, **H** to heal, **N** or **Right** to
advance after a fight, **S** to save, **L** to load, and **Q** or **Esc** to
quit. No Enter is needed. A bad save is rejected without changing your
state. Use `aevix run -- another-save.json` to choose another file.
