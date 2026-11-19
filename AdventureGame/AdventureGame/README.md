# Python Adventure Game

## Problem Statement

Build a text-based treasure hunt in Python. The player chooses a forest or cave
route, makes a decision on that route, and, if they reach the vault, finds a key
to unlock it. The game explains invalid choices and repeats the same question.
A loss ends the game; a win gives the player the option to start a new round.

## How to Run

From the `AdventureGame` folder, run:

```bash
python3 adventure_game.py
```

The game shows the available choices at each step. Answers are case-insensitive
and can include leading or trailing spaces. No third-party packages are needed.

## Design

`ask_choice()` validates and normalizes input. `play_game()` manages the story
and replay. `play_vault()` remembers whether the player has found the key during
that visit. If the player wins and starts a new round, the new vault visit
starts without a key.

## Tests

```bash
python3 -m unittest -v test_adventure_games
```

Six automated tests cover the forest and cave loss paths, the locked vault
and successful unlock, replay and key reset, invalid input and normalization,
and searching twice without finding a second key.