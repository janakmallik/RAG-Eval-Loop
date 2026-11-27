#!/usr/bin/env python3
"""Export FastAPI Discussions (Questions, answered) in a date range via GraphQL."""

import json
import os
import sys
import time
import urllib.request

TOKEN = os.environ.get("GITHUB_TOKEN")
if not TOKEN:
    sys.exit("GITHUB_TOKEN not set")

OWNER, REPO = "fastapi", "fastapi"
DATE_FROM = "2024-09-01"
DATE_TO = "2026-11-27"
OUT = os.path.expanduser("~/RAG-Eval-Loop/corpus/raw-discussions/discussions.jsonl")

QUERY = """
query($owner:String!, $repo:String!, $cursor:String) {
  repository(owner:$owner, name:$repo) {
    discussions(first:50, after:$cursor, answered:true, categoryId:null) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title url createdAt closedAt
        answer { bodyText createdAt }
        category { name }
        comments(first:20) { nodes { bodyText author { login } createdAt } }
      }
    }
  }
}
"""


def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


seen_ids, kept, pages = set(), 0, 0
cursor = None
os.makedirs(os.path.dirname(OUT), exist_ok=True)
f = open(OUT, "w")

while True:
    pages += 1
    data = gql(QUERY, {"owner": OWNER, "repo": REPO, "cursor": cursor})
    if "errors" in data:
        sys.exit(f"GraphQL error: {data['errors']}")
    d = data["data"]["repository"]["discussions"]
    for n in d["nodes"]:
        if n["number"] in seen_ids:
            continue
        seen_ids.add(n["number"])
        if not (DATE_FROM <= n["createdAt"][:10] <= DATE_TO):
            continue
        if n["category"]["name"] != "Questions":
            continue
        if not n["answer"]:
            continue
        kept += 1
        f.write(
            json.dumps(
                {
                    "number": n["number"],
                    "title": n["title"],
                    "url": n["url"],
                    "created_at": n["createdAt"],
                    "closed_at": n["closedAt"],
                    "category": n["category"]["name"],
                    "answer": n["answer"]["bodyText"],
                    "answer_created_at": n["answer"]["createdAt"],
                    "comments": [
                        {
                            "author": c["author"]["login"] if c["author"] else None,
                            "body": c["bodyText"],
                            "created_at": c["createdAt"],
                        }
                        for c in n["comments"]["nodes"]
                    ],
                }
            )
            + "\n"
        )
        if kept % 25 == 0:
            print(f"  pages={pages} kept={kept} cursor={n['number']}", file=sys.stderr)
    if not d["pageInfo"]["hasNextPage"]:
        break
    cursor = d["pageInfo"]["endCursor"]
    time.sleep(0.5)

f.close()
print(
    f"Done. pages={pages} total_unique={len(seen_ids)} kept_in_range_and_answered={kept}"
)
print(f"Output: {OUT}")
