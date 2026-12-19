# Transcript replay

Run the experiment from the folder containing replay.py. It requires Python 3.10 or later and uses only the standard library.

~~~powershell
python replay.py
~~~

[notes.tsv](notes.tsv) contains the synthetic reference frames and transcript snapshots. The six hypotheses in each row are separated by a vertical bar. Their times are 0.5, 1.0, 1.5, 2.0, 2.5 and 3.0 seconds, with finalization at the last update. A blank reference action denotes an observation with no task. A blank reference deadline denotes a task without a date.

- [summary.csv](results/summary.csv) gives results by policy and scenario.
- [notes.csv](results/notes.csv) gives each note's exposure, corrections, accuracy and lead.
- [trace.csv](results/trace.csv) shows what the extractor proposed and what each policy displayed at every update.
- [tables.tex](results/tables.tex) supplies the report tables.

For a concrete example, inspect P01 in the trace. Eager shows Thursday from 1.0 to 2.0 seconds. Confirm-2 shows Thursday from 1.5 to 2.5 seconds. Both display the wrong deadline for one second.
