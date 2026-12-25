"""Writes the text of a long test meeting (over an hour when spoken) with a known list of action items.

Output: data/long_meeting.txt (to be spoken with make_long_meeting.ps1) and data/long_meeting_expected.json.
Every topic has some discussion and exactly one action item with a named owner. A fixed seed keeps the text the same on every run.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

random.seed(11)
DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)

OWNERS = ["Priya", "Ravi", "Anita", "Karthik", "Meena", "Suresh", "Divya", "Arjun", "Latha", "Imran", "Nisha", "Gopal"]
TOPICS = ["website redesign", "mobile app release", "customer survey", "office move", "training plan", "security audit", "budget review",
          "vendor contract", "support backlog", "product catalogue", "email campaign", "data migration", "hiring plan", "partner webinar",
          "invoice process", "warehouse layout", "pricing update", "feedback portal", "quality checklist", "travel policy",
          "onboarding guide", "server upgrade", "brand refresh", "loyalty programme", "returns process", "safety drill",
          "annual report", "demo environment", "translation work", "payment gateway", "newsletter", "dashboard rollout",
          "backup schedule", "store opening", "recruitment drive", "api documentation", "customer interviews", "packaging change",
          "holiday rota", "pilot launch"]
VERBS = ["prepare the draft for", "send the summary of", "check the numbers for", "book the review for", "collect the feedback on",
         "update the tracker for", "write to the vendor about", "confirm the dates for", "share the plan for", "test the first part of"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "the end of this week", "the end of next week", "the fifteenth", "the twentieth"]
CONCERN = ["the timeline is tight", "the cost is higher than planned", "two people are away next week", "we are waiting for an approval",
           "the last attempt took longer than expected", "the earlier numbers were not complete", "some customers asked for changes"]
DETAIL = ["the first results look good", "a few small problems were found", "the draft needs another round of reading",
          "the team agreed on a simple approach", "the old way still works for now", "the new way saves about a day each week"]
FILLER = [
    "We spent some time on the {t}.", "The main concern with the {t} is that {c}.", "Last week the team looked at the {t} and {d}.",
    "Nobody had strong objections about the {t}.", "A few people asked how the {t} fits with the other plans.",
    "It was noted that {c}, so we should keep an eye on it.", "On the {t}, {d}.", "We went through the questions about the {t} one by one.",
    "There was a short discussion on whether the {t} can wait until next month.", "Everyone agreed that the {t} matters for the quarter.",
    "We compared the options for the {t} and decided to keep things simple.", "One more point on the {t}: {d}.",
    "The group asked for a clear update on the {t} at the next meeting.", "It was also mentioned that {c}.",
    "For the {t} we will keep the same approach as before, since {d}.", "Please remember that the {t} affects several teams.",
]

expected, paragraphs = [], ["Good morning everyone. This is the monthly planning meeting. We have many topics today, so let us go through them in order."]
for i, topic in enumerate(TOPICS):
    owner = OWNERS[i % len(OWNERS)]
    verb = VERBS[i % len(VERBS)]
    day = DAYS[(i * 3) % len(DAYS)]
    lines = [f"Topic {i + 1}. The {topic}."]
    for _ in range(random.randint(15, 18)):
        lines.append(random.choice(FILLER).format(t=topic, c=random.choice(CONCERN), d=random.choice(DETAIL)))
    lines.insert(random.randint(4, 9), f"{owner} will {verb} the {topic} by {day}.")
    lines.append("That is all on this topic, let us move on.")
    paragraphs.append(" ".join(lines))
    expected.append({"owner": owner, "keyword": topic, "deadline": day})
paragraphs.append("That is everything for today. Thank you all for your time.")

text = "\n\n".join(paragraphs)
(DATA / "long_meeting.txt").write_text(text, encoding="utf8")
(DATA / "long_meeting_expected.json").write_text(json.dumps(expected, indent=1), encoding="utf8")
print(f"{len(text.split())} words, {len(expected)} expected action items")
