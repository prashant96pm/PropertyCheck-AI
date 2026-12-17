"""Check the Gemini setup from the command line: python -m app.ai.check

Prints the backend, model and location, then makes two live calls (a plain reply and one tool call).
Exits 0 when Gemini works, 1 otherwise, so it can run as a deploy check.
"""
import json
import sys

from app.ai import llm


def main() -> int:
    result = llm.check()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result["ok"]:
        print(f"\nGemini works: {result['model']} via {result['backend']}. BhuVani will use it.")
        return 0
    print(f"\nGemini is not working yet: {result.get('error', 'unknown error')}\nBhuVani keeps using the built-in rules engine.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
