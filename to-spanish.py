#!/usr/bin/env python3

import sys
import kizano
import argparse
import subprocess
from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage, SystemMessage

kizano.Config.APP_NAME = 'asthralios'
log = kizano.getLogger(__name__)

SYSTEM_PROMPT = '''
Translate the user's words into Spanish, but keep the context as close as possible to the original
meaning. No prefix, suffix, prose nor follow-up questions. Just the translation. If the user
uploads a file with no query, translate the contents of the file, preserving the newline structure.
Don't convert quotes to em dash.
'''

def main(argv: list[str] | None = None) -> int:
    kizano.log.setLevel(99)
    cfg = kizano.getConfig()
    log.info('Hi, I will translate for you...')
    parser = argparse.ArgumentParser(
        description="Send a system+user prompt to a LangChain provider endpoint.",
    )
    parser.add_argument(
        "--provider",
        default="openai",
        help="Provider to use (default: OpenAI).",
    )
    parser.add_argument(
        "--model",
        default="gemini/gemini-3.1-pro-preview",
        help="Model name to use (default: gemini/gemini-3.1-pro-preview).",
    )
    parser.add_argument(
        "-i",
        "--input",
        help="Input file path (default: stdin).",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Output file path (default: stdout).",
    )

    args = parser.parse_args(argv)
    user_prompt = open(args.input, "r", encoding="utf-8").read() if args.input else sys.stdin.read()
    log.info(f'Read input: {user_prompt}')

    llm = init_chat_model(
        model=args.model,
        model_provider=args.provider,
        api_key=cfg['oui']['api_key'],
    )

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]

    result = llm.invoke(messages)
    content = getattr(result, "content", str(result))
    log.info('Got translation!')
    if not content.endswith('\n'):
        content += '\n'

    if args.output:
        open(args.output, "w", encoding="utf-8").write(content)
    else:
        sys.stdout.write(content)

    # Play a sound to confirm the translation is done
    subprocess.call(['mpv', '--really-quiet', '/home/media/music/sounds/computer_beep_46.mp3'])

    return 0


if __name__ == "__main__":
    sys.exit(main())

