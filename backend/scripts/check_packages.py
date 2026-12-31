"""Ask the public list of security holes (osv.dev) about every installed Python package.

Sends only the names and versions of the packages. Changes nothing. For the packages of the frontend,
"npm audit" does the same.
"""

import sys
from importlib.metadata import distributions

import httpx2

URL = "https://api.osv.dev/v1/querybatch"

type Package = tuple[str, str]


def installed() -> list[Package]:
    return sorted({(each.metadata["Name"], each.version) for each in distributions()})


def question(packages: list[Package]) -> dict:
    return {
        "queries": [
            {"package": {"ecosystem": "PyPI", "name": name}, "version": version} for name, version in packages
        ]
    }


def problems(packages: list[Package], answer: dict) -> list[str]:
    """One line for each package with a known hole. The answer has one result for each question, in order."""
    lines = []
    for (name, version), result in zip(packages, answer["results"], strict=True):
        if holes := result.get("vulns"):
            lines.append(f"{name} {version}: {', '.join(hole['id'] for hole in holes)}")
    return lines


def main() -> int:
    packages = installed()
    try:
        response = httpx2.post(URL, json=question(packages), timeout=30)
        response.raise_for_status()
    except httpx2.HTTPError as error:
        print(f"The list could not be asked: {error}", file=sys.stderr)
        return 1
    found = problems(packages, response.json())
    if found:
        print("PROBLEM: these packages have known holes. Look them up on https://osv.dev, then update them.")
        print("\n".join(found))
        return 1
    print(f"OK: none of the {len(packages)} installed packages has a known hole.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
