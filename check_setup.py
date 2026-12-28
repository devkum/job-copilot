"""
check_setup.py: is my Claude API key working? Free to run.

    python check_setup.py

It can't see your credit balance. If that is empty, the app tells you when you read a resume.
"""

import anthropic

import config
from ai.client import has_api_key


def main() -> None:
    if not has_api_key():
        print("NOT READY: no API key found. Copy .env.example to .env and put your key in it.")
        return
    try:
        # Looking up the model proves the key works and that it may use this model. It is free.
        model = anthropic.Anthropic().models.retrieve(config.DEFAULT_MODEL)
        print(f"READY: your key works and can use {model.display_name}.")
    except anthropic.AuthenticationError:
        print("NOT READY: Claude rejected the key. Check it in your .env file.")
    except anthropic.APIConnectionError:
        print("NOT READY: could not reach Claude. Check your internet connection.")
    except anthropic.APIStatusError as error:
        print(f"NOT READY: Claude returned an error ({error.status_code}): {error.message}")


if __name__ == "__main__":
    main()
