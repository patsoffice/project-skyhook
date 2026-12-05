### Writing Style

Applies to everything written here: code comments, doc comments, Markdown under
`docs/`, commit messages, and beads issue titles, descriptions and close reasons.

- **No em dashes.** Not `—`, and not `--` standing in for one. Use a colon when
  the second half explains the first, a semicolon when the halves are
  independent, parentheses for an aside, or two sentences. En dashes stay where
  they mean a range (`0x0000–0x03FF`, `pp15-16`).
- **American spelling**, without exception: color, behavior, modeled, modeling,
  center, analog, catalog, normalize, localize.
- **Do not retrofit either rule into already-committed text.** A commit that
  rewrites prose to fix a dash is noise in the blame, and the rules exist to
  govern what gets added from here on. Fix them only in lines a change is
  already touching for another reason.

Both rules are easy to break while writing at length, and easiest to break in
exactly the places that matter most: a long doc comment, a commit body, an issue
close reason. Check the diff before committing rather than trusting the draft.
Two passes over the added lines catch both:

```bash
git add -A -N   # or a NEW FILE is invisible to both passes below
sak git diff | sak fs grep '^\+.*—' -
sak git diff | sak fs grep -i '^\+.*(behaviour|colour|favour|flavour|honour|labour|neighbour|rumour|humour|armour|vapour|odour|centre|metre|litre|fibre|calibre|lustre|spectre|theatre|labell|modell|travell|cancell|signall|levell|totall|fuell|marvell|normalis|initialis|optimis|recognis|utilis|localis|summaris|standardis|prioritis|minimis|maximis|synchronis|serialis|sanitis|organis[ei]|analys(e|ing)|emphasis(e|ing)|defence|offence|pretence|licence|practise|analogue|grey|whilst|amongst|sceptic)' -
```

That second pattern is long because it covers the *rules* that produce British
spellings rather than a handful of remembered words: `-our` for `-or`, `-re` for
`-er`, a doubled `l` before a suffix, `-ise`/`-isation` for `-ize`/`-ization`,
and `-ce` for `-se` in nouns. A short list only catches what somebody already
noticed, which is how `labelling` went through a check that was watching
`modelled`.

The words that actually slip in emulator prose are `modelled`, `modelling`,
`behaviour`, `centre` and `labelling`, and the whole `-ise` family in longer
prose.

Three notes on the pattern, so it is maintained rather than replaced:

- The awkward `analys(e|ing)`, `emphasis(e|ing)` and `organis[ei]` spellings are
  deliberate. Their bare stems are substrings of `analysis`, `emphasis` and
  `organism`, which are correct everywhere and would report on every commit
  until somebody deleted the whole check.
- `catalogue`, `programme` and `dialogue` are **not** in it. The first two are
  already load-bearing in this repo (`every_registered_machine_is_catalogued`, a
  beads issue id), and all three are defensible in American English, so flagging
  them would cost more than it caught.
- Run it **before each commit**, not once over a batch. It reads added lines
  only, so a stale run says nothing about what you just wrote.
- The `git add -A -N` is not optional. `git diff` does not show untracked files
  at all, so a whole new doc goes through both passes untouched and reports
  clean. That is how `levelling` reached a committed
  `docs/schematics/toobin-audio-output.md` in the same session that widened this
  list to catch it.
- **Do not append anything to these two lines, and do not redirect their
  stderr.** A check that prints nothing is indistinguishable from a check that
  passed. Piping the result through a stage that rejects its arguments (`sak fs
  cut -c` is not a thing) under a `2>/dev/null` produces a confident, silent,
  permanent all-clear.

### Commit Style

- Prefix: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`
- Summary line under 80 chars with counts where relevant
- Write the summary in the imperative mood and keep it near 50 chars, so `git log --oneline` shows it whole
- Wrap the body at 72 columns
- Body: each logical change on its own `-` bullet
- Summarize what was added/changed and why, not just file names
## Emulator (phosphor MCP)

The phosphor MCP server starts with no arguments and boots nothing. The
agent drives everything through its tools. Paths below are relative and
resolve against the server's working directory, which is the project
root. If the server ever starts elsewhere, status shows the resolved
path and errors name the directory it looked in.

- Build first with `make`, then open the machine:
  open {"machine": "skyhook", "rom_path": "build/skyhook.zip",
        "elf": ["build/game.elf", "build/bios.elf"]}
  open returns the status: machine, CPUs (0 is the M68010, 1 is the
  6502), inputs, watchdog support, and which CPUs the ELF files label.
- Run and look: run_frames {"n": 600, "stop_on_watchdog": true}, then
  screenshot {} and cpu_state {}. A watchdog fire stops the run in that
  frame and reports the last kick and each frame's PC, named from the
  symbols.
- Inspect by name: read_var {"name": "vblank_count"},
  disassemble {"addr": "_vblank", "count": 8}, or arm a watch and run
  one frame to see each write with its PC.
- Go back and trace: run_to_frame {"n": 130} cold-boots and replays
  the logged inputs and pokes. trace steps instruction by instruction
  from there, then restores the machine.
- After a code change, run make and call reload {}. That boots the new
  zip cold and re-reads the ELF files, and watches stay armed. If
  status warns the zip is older than an ELF, run make again.
