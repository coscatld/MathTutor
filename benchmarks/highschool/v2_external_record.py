"""Record local adapter returns only for replay of the repository's synthetic correction case.

Run on loopback in an isolated test environment. The private trace contains generated text.
Keep it in build/, and never expose the recorder to personal or unrelated traffic.
"""
import argparse
import hashlib
import json
from pathlib import Path

if __package__:
    from . import local_qwen
else:
    import local_qwen


def serve(directory, trace):
    load = local_qwen.load

    def capture(path):
        generate = load(path)

        def wrapped(messages, *args):
            result = generate(messages, *args)
            text, prompt, completion, status = result
            data = json.dumps(messages, sort_keys=True, ensure_ascii=False).encode()
            record = dict(messages_sha256=hashlib.sha256(data).hexdigest(), text=text,
                          input_tokens=prompt, output_tokens=completion, status=status)
            with trace.open("a", encoding="utf8") as sink:
                print(json.dumps(record, ensure_ascii=False), file=sink)
            return result

        return wrapped

    local_qwen.load = capture
    try:
        local_qwen.serve(directory, 18765)
    finally:
        local_qwen.load = load


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("trace", type=Path)
    args = p.parse_args()
    serve(args.directory, args.trace)
