"""Extract same-repository issue references from REST pull request material."""
import re


def issue_numbers(pr, timeline, repo):
    text = (pr.get("title") or "") + "\n" + (pr.get("body") or "")
    # Bare references must not be part of other-repo#123 or a word.
    nums = {int(n) for n in re.findall(r"(?<![\w/.-])#(\d+)\b", text)}
    owner, name = repo.split("/", 1)
    qualified = re.compile(r"(?<![\w/.-])" + re.escape(repo) + r"#(\d+)\b", re.I)
    urls = re.compile(r"/" + re.escape(owner) + r"/" + re.escape(name) + r"/issues/(\d+)\b", re.I)
    nums.update(int(n) for n in qualified.findall(text))
    nums.update(int(n) for n in urls.findall(text))
    for event in timeline:
        issue = (event.get("source") or {}).get("issue") or event.get("subject") or {}
        url = (issue.get("repository_url") or "").lower()
        if issue.get("number") and not issue.get("pull_request") and url.endswith("/repos/" + repo.lower()):
            nums.add(issue["number"])
        elif str(issue.get("type") or "").lower() == "issue":
            match = re.search(r"/repos/" + re.escape(repo) + r"/issues/(\d+)$", issue.get("url") or "", re.I)
            if match:
                nums.add(int(match.group(1)))
    nums.discard(pr.get("number"))
    return sorted(nums)
