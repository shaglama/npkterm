#!/usr/bin/env python3
"""WP-TRM-24 (AT-TRM-01, AT-TRM-21): what can be known without running anything.

- NIKOS proves what reads the bytes of a program: the parser with its parameters and strings, base64, pasted text, the keys of pictures, colours, the
  widths of characters and the cells of a row.
  How a list grows is the standard library's matter: push_model stands for that.
- None of it works with floating point."""

from pathlib import Path

import suite

program = suite.Program(Path(__file__).with_suffix(".npk"))
program.both()
program.prove("proof_parser", "proof_base64", "proof_paste", "proof_commands", "proof_width", "proof_cells", domains="interval", models=("prelude.list_push<uint8>=trm24_proofs.push_model",))
program.no_floats()
print(f"OK {Path(__file__).name}")
