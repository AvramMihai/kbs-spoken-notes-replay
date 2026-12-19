"""Replay timestamped transcript snapshots through three preview policies."""

import csv
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
RECORDING_DATE = date(2026, 12, 18)
UPDATE_MS = 500
POLICIES = ("eager", "confirm2", "final_only")
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
           "six": 6, "seven": 7, "eight": 8, "nine": 9}
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday",
            "friday", "saturday", "sunday")
CUE = re.compile(r"(?:remind me to|remember to|i need to|i have to) (.+)")
DEADLINE = re.compile(
    r" (?:by |on )?(today|tomorrow|(?:next )?(?:" + "|".join(WEEKDAYS)
    + r")|in (?:\d{1,2}|" + "|".join(NUMBERS) + r") days?)$"
)


@dataclass(frozen=True)
class Task:
    action: str
    deadline: date | None


@dataclass(frozen=True)
class Note:
    id: str
    scenario: str
    gold: Task | None
    snapshots: tuple[str, ...]


def load_notes(path):
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    notes = []
    seen = set()
    for row in rows:
        snapshots = tuple(text.strip() for text in row["snapshots"].split("|"))
        if row["id"] in seen or len(snapshots) < 2 or not all(snapshots):
            raise ValueError(f"Invalid trace {row['id']}")
        seen.add(row["id"])
        deadline = date.fromisoformat(row["deadline"]) if row["deadline"] else None
        if not row["action"] and deadline:
            raise ValueError(f"Deadline without an action in {row['id']}")
        gold = Task(row["action"], deadline) if row["action"] else None
        notes.append(Note(row["id"], row["scenario"], gold, snapshots))
    return notes


def normalize_deadline(phrase, recording_date):
    if phrase == "today":
        return recording_date
    if phrase == "tomorrow":
        return recording_date + timedelta(days=1)
    if phrase.startswith("in "):
        count = phrase.split()[1]
        days = int(count) if count.isdecimal() else NUMBERS[count]
        return recording_date + timedelta(days=days)
    weekday = WEEKDAYS.index(phrase.removeprefix("next "))
    days = (weekday - recording_date.weekday()) % 7 or 7
    return recording_date + timedelta(days=days)


def extract(text, recording_date=RECORDING_DATE):
    for sentence in re.split(r"[.!?]+", text.lower()):
        match = CUE.fullmatch(" ".join(sentence.split()))
        if match:
            action = match[1]
            due = DEADLINE.search(action)
            if due:
                return Task(action[:due.start()], normalize_deadline(due[1], recording_date))
            return Task(action, None)
    return None


def preview(candidates, policy):
    published = None
    result = []
    for index, candidate in enumerate(candidates):
        final = index == len(candidates) - 1
        if final or policy == "eager":
            published = candidate
        elif policy == "confirm2" and index > 0 and candidate == candidates[index - 1]:
            published = candidate
        result.append(published)
    return result


def score(note, policy, output):
    # Each nonfinal snapshot owns the following interval. The final state is
    # scored separately, since the capture trace ends as soon as it arrives.
    history = output[:-1]
    wrong_ms = UPDATE_MS * sum(task is not None and task != note.gold for task in history)
    corrections = sum(before is not None and before != after
                      for before, after in zip(output, output[1:]))
    exact = output[-1] == note.gold
    lead_ms = None
    if exact and note.gold is not None:
        start = len(output) - 1
        while start > 0 and output[start - 1] == note.gold:
            start -= 1
        lead_ms = UPDATE_MS * (len(output) - 1 - start)
    return {
        "id": note.id, "scenario": note.scenario, "policy": policy,
        "gold_task": int(note.gold is not None), "final_exact": int(exact),
        "wrong_preview_ms": wrong_ms, "corrections": corrections,
        "stable_correct_lead_ms": lead_ms,
    }


def summarize(rows):
    leads = [r["stable_correct_lead_ms"] for r in rows
             if r["stable_correct_lead_ms"] is not None]
    return {
        "notes": len(rows),
        "final_exact": sum(r["final_exact"] for r in rows),
        "wrong_notes": sum(r["wrong_preview_ms"] > 0 for r in rows),
        "wrong_seconds": sum(r["wrong_preview_ms"] for r in rows) / 1000,
        "corrections": sum(r["corrections"] for r in rows),
        "stable_tasks": len(leads),
        "early_tasks": sum(lead > 0 for lead in leads),
        "median_lead_seconds": median(leads) / 1000 if leads else None,
    }


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_tables(path, summaries):
    lines = ["% Generated by replay.py from notes.tsv."]
    overall = [r for r in summaries if r["scenario"] == "all"]
    lines.append(r"\newcommand{\techOverallRows}{%")
    for label, display in (
        ("Final exact", lambda r: f'{r["final_exact"]}/{r["notes"]}'),
        ("Notes with wrong previews", lambda r: str(r["wrong_notes"])),
        ("Incorrect exposure (s)", lambda r: f'{r["wrong_seconds"]:.1f}'),
        ("Corrections", lambda r: str(r["corrections"])),
        ("Early stable correct", lambda r: f'{r["early_tasks"]}/{r["stable_tasks"]}'),
        ("Median stable lead (s)", lambda r: f'{r["median_lead_seconds"]:.2f}'),
    ):
        lines.append(f'{label} & {" & ".join(map(display, overall))} ' + r"\\")
    lines.append("}")
    for scenario in dict.fromkeys(r["scenario"] for r in summaries if r["scenario"] != "all"):
        rows = [r for r in summaries if r["scenario"] == scenario]
        label = scenario.replace("_", "").capitalize()
        cells = " & ".join(
            f'{r["wrong_seconds"]:.1f} / {r["corrections"]}' for r in rows
        )
        name = scenario.replace("_", " ").capitalize()
        lines.append(rf"\newcommand{{\tech{label}Group}}{{{name} & {cells} \\}}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    rows = []
    trace = []
    notes = load_notes(ROOT / "notes.tsv")
    for note in notes:
        candidates = [extract(text) for text in note.snapshots]
        for policy in POLICIES:
            shown = preview(candidates, policy)
            rows.append(score(note, policy, shown))
            for index, (text, candidate, published) in enumerate(
                zip(note.snapshots, candidates, shown)
            ):
                trace.append({
                    "id": note.id, "policy": policy,
                    "time_ms": (index + 1) * UPDATE_MS,
                    "final": int(index == len(shown) - 1), "transcript": text,
                    "candidate_action": candidate.action if candidate else "",
                    "candidate_deadline": candidate.deadline if candidate else "",
                    "shown_action": published.action if published else "",
                    "shown_deadline": published.deadline if published else "",
                })
    scenarios = ["all", *dict.fromkeys(note.scenario for note in notes)]
    summaries = [
        {"scenario": scenario, "policy": policy, **summarize([
            r for r in rows if r["policy"] == policy
            and (scenario == "all" or r["scenario"] == scenario)
        ])}
        for scenario in scenarios for policy in POLICIES
    ]
    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    write_csv(results / "notes.csv", rows)
    write_csv(results / "trace.csv", trace)
    write_csv(results / "summary.csv", summaries)
    write_tables(results / "tables.tex", summaries)
    for row in summaries[:len(POLICIES)]:
        print(row)


if __name__ == "__main__":
    main()
