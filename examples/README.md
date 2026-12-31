# Replaying the sample logs

From the repository root run:

    python framebench.py examples/base.csv examples/early.csv --warmup 30

Each file contains three rounds of 230 observations. After warm-up, compare the 600 paired observations against result.json. Frame names and output identifiers are pseudonyms shared by both files.
