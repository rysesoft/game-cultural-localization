# Game Cultural Localization

Use this plugin to translate game text or review an existing draft in context. It checks how a line reads to a player and whether the result preserves placeholders, tags and other technical constraints. Python 3.15 is required.

## Use the plugin

Extract the ZIP. For Antigravity, run the following command from the directory containing the extracted folder, then start a new conversation.

```sh
agy plugin install ./game-cultural-localization
```

For example, ask the agent to review a quest table.

> /game-cultural-localization Review the Turkish drafts in this game's quest table. Find out where each line appears first. Ask me about any unidentified speakers. Save the proposed changes and reasons outside the game folder.

The agent reads the game and builds a context map. An announcement needs its audience and formatting rules. A quest may also need character relationships and quest conditions. Jurors receive the target text and the blind view of the context.

## Run your first check

For a CSV table with columns `key,en,tr-TR`, run the command below from the package root. This check runs without a model.

```sh
python gcl.py check examples/sample.csv --locale tr-TR --src-field en --dst-field tr-TR --fail-on-error
```

Use `gcl.py run` for a jury review. Choose `--dry-run` to exercise the files and pipeline with fake models. Actual language judgments require `--live` and the configured providers' environment keys. Supply the draft column when reviewing an existing translation. The example assumes the context map already exists and `job` is a work folder outside the game.

```sh
python gcl.py run ../game/strings.csv --locale tr-TR --draft-field tr-TR --context-map ../job/context/CONTEXT_MAP.md --workdir ../job/trial/tr-TR --dry-run
```

Use a separate work folder for live runs and reuse that folder when resuming an interrupted live run. The optional `--input-token-budget N` limits the estimated cumulative input for one jury process. Use `gcl.py budget` to read usage logs and `gcl.py export` to write reviewed decisions in the game's format to a separate directory. Add `--help` to any command for its options. The complete reference is in `skills/game-cultural-localization/scripts/CLI_REFERENCE.md`.
